from contextlib import asynccontextmanager
from datetime import date
import time
from typing import Any, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.calculator import evaluate_deterministic_rules
from app.database import get_conn, init_db
from app.llm_service import (
    LLMUsageMetrics,
    analyze_cross_policies,
    answer_coverage_question,
    classify_claim_triage,
    extract_policy_identity,
    extract_text_with_vision,
    get_last_usage_metrics,
)
from app.pdf_service import inspect_pdf_pages
from app.schemas import (
    AuditSummaryResponse,
    ClaimTriageRequest,
    ClaimTriageResult,
    CoverageAnswer,
    CoverageQuestionRequest,
    CrossPolicyAnalysisRequest,
    CrossPolicyAnalysisResult,
    PolicyIdentity,
    PolicyPreviewResponse,
    PolicyRecord,
    PolicyType,
    TriageDecision,
)

load_dotenv()


def _build_demo_policy() -> tuple[str, int, str, PolicyIdentity]:
    """Build a realistic multi-page Israeli car insurance policy in Hebrew."""
    current_year = date.today().year
    start = date(current_year, 1, 1)
    end = date(current_year, 12, 31)

    raw_text = (
        f"--- [עמוד 1] ---\n"
        f"חברת מגן ישראל ביטוח בע\"מ — פוליסת ביטוח רכב מקיף מס' CF-IL-{current_year}-88412.\n"
        f"שם המבוטח: דניאל זילבר. תקופת הביטוח: {start.isoformat()} עד {end.isoformat()}.\n"
        f"פרק א' — כיסוי נזקי תאונה, התנגשות, גניבה ושריפה עד תקרת כיסוי של 180,000 ש\"ח.\n"
        f"ביטוח אחריות כלפי צד שלישי (צד ג') עד לסכום של 1,000,000 ש\"ח למקרה.\n\n"
        f"--- [עמוד 2] ---\n"
        f"דף רשימה — השתתפות עצמית והרחבות:\n"
        f"השתתפות עצמית בסיסית לתאונה: 1,500 ש\"ח.\n"
        f"הרחבת נהג צעיר (גילאי 21 עד 23 כולל): הפוליסה כוללת כיסוי לנהג צעיר בעל רישיון תקף, "
        f"בכפוף לתוספת השתתפות עצמית של 750 ש\"ח מעבר להשתתפות הבסיסית.\n"
        f"כיסוי שמשות ושירותי גרירה וחילוץ 24/7 כלול ללא השתתפות עצמית.\n\n"
        f"--- [עמוד 3] ---\n"
        f"חריגים כלליים ותנאים להגשת תביעה:\n"
        f"1. הפוליסה אינה מכסה נהיגה תחת השפעת אלכוהול או סמים, או נהיגה ללא רישיון נהיגה תקף.\n"
        f"2. הפוליסה אינה מכסה נזק שנגרם במתכוון או בעת השתתפות במרוצי רכב.\n"
        f"3. בעת הגשת תביעה יש לצרף דוח שמאי, צילום רישיון נהיגה ותמונות מזירת האירוע "
        f"(ובמקרה גניבה או פגע וברח — אישור משטרה)."
    )

    identity = PolicyIdentity(
        policy_number=f"CF-IL-{current_year}-88412",
        insurer_name="מגן ישראל ביטוח בע\"מ",
        policy_type=PolicyType.CAR,
        insured_name="דניאל זילבר",
        start_date=start,
        expiration_date=end,
        base_deductible_ils=1500.0,
        young_driver_covered=True,
        young_driver_extra_deductible_ils=750.0,
        max_coverage_limit_ils=180000.0,
        key_coverages=[
            "ביטוח מקיף לנזקי תאונה והתנגשות",
            "ביטוח צד ג' עד 1,000,000 ₪",
            "הרחבת נהג צעיר (גיל 21–23)",
            "שמשות, גניבה ושירותי גרירה 24/7",
        ],
        key_exclusions=[
            "נהיגה תחת השפעת אלכוהול או סמים",
            "נהיגה ללא רישיון נהיגה תקף",
            "נזק מכוון או השתתפות במרוצים",
        ],
    )
    return f"demo_car_policy_{current_year}.pdf", 3, raw_text, identity


def _insert_policy(
    filename: str, page_count: int, raw_text: str, identity: PolicyIdentity
) -> PolicyRecord:
    """Persist a policy in SQLite and return its PolicyRecord."""
    with get_conn() as conn:
        cursor = conn.execute(
            """
            INSERT INTO policies (filename, page_count, raw_text, identity_json)
            VALUES (?, ?, ?, ?);
            """,
            (filename, page_count, raw_text, identity.model_dump_json()),
        )
        policy_id = int(cursor.lastrowid)

    return PolicyRecord(
        id=policy_id,
        filename=filename,
        page_count=page_count,
        **identity.model_dump(),
    )


def _log_audit(
    endpoint: str,
    policy_id: Optional[int],
    latency_ms: int,
    confidence_score: Optional[float],
    decision_summary: str,
    usage: Optional[LLMUsageMetrics] = None,
) -> None:
    """Record an AI/API execution entry with FinOps token/cost telemetry in audit_logs."""
    metrics = usage or LLMUsageMetrics()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO audit_logs (
                endpoint, policy_id, latency_ms, confidence_score, decision_summary,
                input_tokens, output_tokens, estimated_cost_usd, is_offline_fallback
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                endpoint,
                policy_id,
                latency_ms,
                confidence_score,
                decision_summary,
                metrics.input_tokens,
                metrics.output_tokens,
                metrics.estimated_cost_usd,
                1 if metrics.is_offline_fallback else 0,
            ),
        )


def _get_policy_or_404(policy_id: int) -> tuple[PolicyRecord, str]:
    """Fetch a stored policy and its raw text, or raise HTTP 404."""
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT id, filename, page_count, raw_text, identity_json
            FROM policies
            WHERE id = ?;
            """,
            (policy_id,),
        ).fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="הפוליסה המבוקשת לא נמצאה במערכת.")

    identity = PolicyIdentity.model_validate_json(row["identity_json"])
    record = PolicyRecord(
        id=row["id"],
        filename=row["filename"],
        page_count=row["page_count"],
        **identity.model_dump(),
    )
    return record, row["raw_text"]


def seed_demo_policy() -> PolicyRecord:
    """Insert and return the built-in Hebrew car insurance demo policy."""
    filename, page_count, raw_text, identity = _build_demo_policy()
    return _insert_policy(filename, page_count, raw_text, identity)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    with get_conn() as conn:
        count_row = conn.execute("SELECT COUNT(*) AS cnt FROM policies;").fetchone()
        if count_row is not None and count_row["cnt"] == 0:
            seed_demo_policy()
    yield


app = FastAPI(
    title="CoverFlow API",
    description="מנוע AI לניתוח פוליסות ומיון תביעות",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "coverflow-backend"}


@app.post("/api/policies/seed-demo", response_model=PolicyRecord)
def api_seed_demo_policy() -> PolicyRecord:
    return seed_demo_policy()


@app.post("/api/policies/seed-second-demo", response_model=PolicyRecord)
def api_seed_second_demo_policy() -> PolicyRecord:
    current_year = date.today().year
    start = date(current_year, 1, 1)
    end = date(current_year, 12, 31)
    raw_text = (
        f"--- [עמוד 1] ---\n"
        f"חברת הפניקס ביטוח בע\"מ — פוליסת שירותי דרך, שמשות ובריאות משלימה לתאונות מס' PHX-{current_year}-44920.\n"
        f"שם המבוטח: דניאל זילבר. תקופת הביטוח: {start.isoformat()} עד {end.isoformat()}.\n"
        f"כיסוי שמשות ושירותי דרך וגרירה 24/7 ללא השתתפות עצמית.\n"
        f"כיסוי אמבולטורי ותאונות אישיות משלים עד 75,000 ש\"ח."
    )
    identity = PolicyIdentity(
        policy_number=f"PHX-{current_year}-44920",
        insurer_name="הפניקס חברה לביטוח",
        policy_type=PolicyType.CAR,
        insured_name="דניאל זילבר",
        start_date=start,
        expiration_date=end,
        base_deductible_ils=1200.0,
        young_driver_covered=True,
        young_driver_extra_deductible_ils=500.0,
        max_coverage_limit_ils=75000.0,
        key_coverages=[
            "שמשות ושירותי דרך וגרירה 24/7",
            "כיסוי תאונות אישיות ואמבולטורי משלים",
        ],
        key_exclusions=[
            "נהיגה ללא רישיון תקף",
            "פעילות ספורט אתגרי ממונעת",
        ],
    )
    return _insert_policy(
        f"demo_complementary_policy_{current_year}.pdf", 1, raw_text, identity
    )


@app.post("/api/policies/cross-analyze", response_model=CrossPolicyAnalysisResult)
async def cross_analyze_policies(
    payload: CrossPolicyAnalysisRequest,
) -> CrossPolicyAnalysisResult:
    unique_ids = list(dict.fromkeys(payload.policy_ids))
    if len(unique_ids) < 2:
        raise HTTPException(
            status_code=400,
            detail="יש לבחור לפחות שתי פוליסות שונות לצורך השוואת כפילויות ופערי כיסוי.",
        )

    started = time.perf_counter()
    policies_data: list[dict] = []
    analyzed_records: list[PolicyRecord] = []
    for pid in unique_ids:
        record, raw_text = _get_policy_or_404(pid)
        analyzed_records.append(record)
        policies_data.append({"record": record, "raw_text": raw_text})

    if len({rec.policy_number for rec in analyzed_records}) < 2:
        raise HTTPException(
            status_code=400,
            detail="יש לבחור שתי פוליסות שונות להשוואה.",
        )

    analysis = await analyze_cross_policies(policies_data)
    usage = get_last_usage_metrics()
    total_savings = round(
        sum(item.estimated_annual_savings_ils for item in analysis.overlaps), 2
    )
    latency_ms = int((time.perf_counter() - started) * 1000)

    _log_audit(
        endpoint="/api/policies/cross-analyze",
        policy_id=unique_ids[0],
        latency_ms=latency_ms,
        confidence_score=analysis.confidence_score,
        decision_summary=(
            f"השוואת {len(unique_ids)} פוליסות: "
            f"{len(analysis.overlaps)} כפילויות, {len(analysis.coverage_gaps)} פערים, "
            f"חיסכון={total_savings:,.0f} ₪"
        ),
        usage=usage,
    )

    return CrossPolicyAnalysisResult(
        analyzed_policies=analyzed_records,
        overlaps=analysis.overlaps,
        coverage_gaps=analysis.coverage_gaps,
        executive_summary_hebrew=analysis.executive_summary_hebrew,
        total_estimated_annual_savings_ils=total_savings,
        confidence_score=analysis.confidence_score,
        latency_ms=latency_ms,
    )


async def _extract_policy_preview(file: UploadFile) -> PolicyPreviewResponse:
    """Validate uploaded PDF/image, extract text (with Vision OCR fallback), and extract identity."""
    filename = file.filename or "policy.pdf"
    lower_name = filename.lower()
    image_mime_map = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
    }
    matched_image_ext = next((ext for ext in image_mime_map if lower_name.endswith(ext)), None)

    if not lower_name.endswith(".pdf") and matched_image_ext is None:
        raise HTTPException(
            status_code=400,
            detail="ניתן להעלות קבצים בפורמט PDF או תמונה (.pdf, .png, .jpg, .jpeg) בלבד.",
        )

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=422, detail="הקובץ שהועלה ריק.")

    if matched_image_ext is not None:
        try:
            raw_text = await extract_text_with_vision(
                file_bytes, image_mime_map[matched_image_ext]
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        page_count = 1
    else:
        try:
            pdf_info = inspect_pdf_pages(file_bytes)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        page_count = pdf_info["page_count"]
        if pdf_info["needs_vision_ocr"]:
            try:
                raw_text = await extract_text_with_vision(file_bytes, "application/pdf")
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
        else:
            raw_text = pdf_info["text"]

    identity = await extract_policy_identity(raw_text)
    return PolicyPreviewResponse(
        filename=filename,
        page_count=page_count,
        raw_text=raw_text,
        extracted_identity=identity,
    )


@app.post("/api/policies/extract-preview", response_model=PolicyPreviewResponse)
async def extract_policy_preview(file: UploadFile = File(...)) -> PolicyPreviewResponse:
    return await _extract_policy_preview(file)


@app.post("/api/policies/confirm", response_model=PolicyRecord)
def confirm_policy(payload: PolicyPreviewResponse) -> PolicyRecord:
    started = time.perf_counter()
    record = _insert_policy(
        payload.filename,
        payload.page_count,
        payload.raw_text,
        payload.extracted_identity,
    )
    latency_ms = int((time.perf_counter() - started) * 1000)

    _log_audit(
        endpoint="/api/policies/confirm",
        policy_id=record.id,
        latency_ms=latency_ms,
        confidence_score=1.0,
        decision_summary=f"אישור ושמירת פוליסה {record.policy_number} ({record.page_count} עמודים)",
    )
    return record


@app.post("/api/policies/upload", response_model=PolicyRecord)
async def upload_policy(file: UploadFile = File(...)) -> PolicyRecord:
    started = time.perf_counter()
    preview = await _extract_policy_preview(file)
    usage = get_last_usage_metrics()
    record = _insert_policy(
        preview.filename,
        preview.page_count,
        preview.raw_text,
        preview.extracted_identity,
    )
    latency_ms = int((time.perf_counter() - started) * 1000)

    _log_audit(
        endpoint="/api/policies/upload",
        policy_id=record.id,
        latency_ms=latency_ms,
        confidence_score=1.0,
        decision_summary=f"קליטת פוליסה {record.policy_number} ({record.page_count} עמודים)",
        usage=usage,
    )
    return record


@app.get("/api/policies", response_model=list[PolicyRecord])
def list_policies() -> list[PolicyRecord]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, filename, page_count, identity_json
            FROM policies
            ORDER BY id DESC;
            """
        ).fetchall()

    results: list[PolicyRecord] = []
    for row in rows:
        identity = PolicyIdentity.model_validate_json(row["identity_json"])
        results.append(
            PolicyRecord(
                id=row["id"],
                filename=row["filename"],
                page_count=row["page_count"],
                **identity.model_dump(),
            )
        )
    return results


@app.post("/api/policies/{policy_id}/ask", response_model=CoverageAnswer)
async def ask_coverage_question(
    policy_id: int, payload: CoverageQuestionRequest
) -> CoverageAnswer:
    started = time.perf_counter()
    policy_record, raw_text = _get_policy_or_404(policy_id)

    financials = evaluate_deterministic_rules(
        policy=policy_record,
        incident_date=payload.incident_date,
        driver_age=payload.driver_age,
        estimated_damage_ils=payload.estimated_damage_ils,
    )
    analysis = await answer_coverage_question(
        raw_text, payload.question, policy_identity=policy_record
    )
    usage = get_last_usage_metrics()
    latency_ms = int((time.perf_counter() - started) * 1000)

    summary = (
        f"Hard-Stop: {financials.hard_stop_reason}"
        if financials.hard_stop_reason
        else f"מכוסה={analysis.is_covered_by_text}, תשלום משוער={financials.estimated_insurer_payout_ils:,.0f} ₪"
    )
    _log_audit(
        endpoint="/api/policies/{policy_id}/ask",
        policy_id=policy_id,
        latency_ms=latency_ms,
        confidence_score=analysis.confidence_score,
        decision_summary=summary,
        usage=usage,
    )

    return CoverageAnswer(
        policy_id=policy_id,
        analysis=analysis,
        financials=financials,
        latency_ms=latency_ms,
    )


@app.post("/api/claims/triage", response_model=ClaimTriageResult)
async def triage_claim(payload: ClaimTriageRequest) -> ClaimTriageResult:
    started = time.perf_counter()
    policy_record, raw_text = _get_policy_or_404(payload.policy_id)

    financials = evaluate_deterministic_rules(
        policy=policy_record,
        incident_date=payload.incident_date,
        driver_age=payload.driver_age,
        estimated_damage_ils=payload.estimated_damage_ils,
    )
    classification = await classify_claim_triage(raw_text, payload)
    usage = get_last_usage_metrics()

    final_decision = (
        TriageDecision.REJECTED_HARD_STOP
        if financials.hard_stop_reason is not None
        else classification.recommended_decision
    )
    latency_ms = int((time.perf_counter() - started) * 1000)

    _log_audit(
        endpoint="/api/claims/triage",
        policy_id=payload.policy_id,
        latency_ms=latency_ms,
        confidence_score=classification.confidence_score,
        decision_summary=f"final_decision={final_decision.value}",
        usage=usage,
    )

    return ClaimTriageResult(
        policy_id=payload.policy_id,
        final_decision=final_decision,
        classification=classification,
        financials=financials,
        latency_ms=latency_ms,
    )


@app.get("/api/audit-logs")
def get_audit_logs() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, endpoint, policy_id, latency_ms, confidence_score, decision_summary,
                   input_tokens, output_tokens, estimated_cost_usd, is_offline_fallback, created_at
            FROM audit_logs
            ORDER BY id DESC
            LIMIT 50;
            """
        ).fetchall()
    results = []
    for row in rows:
        item = dict(row)
        item["is_offline_fallback"] = bool(item.get("is_offline_fallback", 0))
        results.append(item)
    return results


@app.get("/api/audit-logs/summary", response_model=AuditSummaryResponse)
def get_audit_logs_summary() -> AuditSummaryResponse:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_requests,
                COALESCE(SUM(input_tokens), 0) AS total_input_tokens,
                COALESCE(SUM(output_tokens), 0) AS total_output_tokens,
                COALESCE(SUM(estimated_cost_usd), 0.0) AS total_cost_usd,
                COALESCE(AVG(latency_ms), 0.0) AS avg_latency_ms
            FROM audit_logs;
            """
        ).fetchone()

    total_requests = int(row["total_requests"]) if row else 0
    return AuditSummaryResponse(
        total_requests=total_requests,
        total_input_tokens=int(row["total_input_tokens"]) if row else 0,
        total_output_tokens=int(row["total_output_tokens"]) if row else 0,
        total_cost_usd=round(float(row["total_cost_usd"]), 6) if row else 0.0,
        avg_latency_ms=round(float(row["avg_latency_ms"]), 1) if row else 0.0,
        estimated_hours_saved=round((total_requests * 12) / 60, 2),
    )

