import base64
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import date
import logging
import os
import re
from typing import Optional

from google import genai
from google.genai import types
from openai import AsyncOpenAI
from pydantic import BaseModel, Field

from app.citation_verifier import verify_citations
from app.rag_service import retrieve_relevant_chunks
from app.schemas import (
    ClaimTriageRequest,
    CoverageGapItem,
    LLMClaimClassification,
    LLMCoverageAnalysis,
    LLMCrossPolicyAnalysis,
    PolicyIdentity,
    PolicyOverlapItem,
    PolicyType,
    TriageDecision,
)

MODEL_NAME = "gemini-2.5-flash"
OPENAI_MODEL = "gpt-4o-mini"
_GEMINI_PLACEHOLDER = "your_gemini_api_key_here"
_OPENAI_PLACEHOLDER = "your_openai_api_key_here"
logger = logging.getLogger(__name__)


class _LLMCoverageSchema(BaseModel):
    reasoning_steps: str = Field(
        description="ניתוח צעד-אחר-צעד בעברית של הסעיף הרלוונטי והחריגים לפני קביעת הכיסוי"
    )
    is_covered_by_text: bool = Field(description="האם האירוע מכוסה לפי נוסח הפוליסה")
    plain_hebrew_explanation: str = Field(description="הסבר ברור ותמציתי בעברית למבוטח")
    cited_clauses: list[str] = Field(description="ציטוטים מדויקים ומספרי עמודים מהפוליסה")
    conditions_or_caveats: list[str] = Field(description="תנאים מקדימים או סייגים רלוונטיים")
    confidence_score: float = Field(ge=0.0, le=1.0)


@dataclass
class LLMUsageMetrics:
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    is_offline_fallback: bool = False


_last_usage_var: ContextVar[LLMUsageMetrics] = ContextVar(
    "last_llm_usage_metrics", default=LLMUsageMetrics()
)


def calculate_llm_cost_usd(
    input_tokens: int, output_tokens: int, is_offline_fallback: bool
) -> float:
    """Compute estimated LLM cost ($0.15/1M input, $0.60/1M output for gpt-4o-mini & gemini-2.5-flash)."""
    if is_offline_fallback:
        return 0.0
    cost = (input_tokens / 1_000_000) * 0.15 + (output_tokens / 1_000_000) * 0.60
    return round(cost, 6)


# Backward-compatible alias for existing tests
calculate_gemini_cost_usd = calculate_llm_cost_usd


def get_last_usage_metrics() -> LLMUsageMetrics:
    """Return usage metrics recorded by the most recent LLM call in this async context."""
    return _last_usage_var.get()


def _record_offline_usage(input_text: str, output_text: str) -> None:
    in_tok = max(1, len(input_text) // 4)
    out_tok = max(1, len(output_text) // 4)
    _last_usage_var.set(
        LLMUsageMetrics(
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=0.0,
            is_offline_fallback=True,
        )
    )


def _record_gemini_usage(response: object) -> None:
    usage_meta = getattr(response, "usage_metadata", None)
    in_tok = int(getattr(usage_meta, "prompt_token_count", 0) or 0)
    out_tok = int(getattr(usage_meta, "candidates_token_count", 0) or 0)
    _last_usage_var.set(
        LLMUsageMetrics(
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=calculate_llm_cost_usd(in_tok, out_tok, False),
            is_offline_fallback=False,
        )
    )


def _record_openai_usage(completion: object) -> None:
    usage = getattr(completion, "usage", None)
    in_tok = int(getattr(usage, "prompt_tokens", 0) or 0)
    out_tok = int(getattr(usage, "completion_tokens", 0) or 0)
    _last_usage_var.set(
        LLMUsageMetrics(
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=calculate_llm_cost_usd(in_tok, out_tok, False),
            is_offline_fallback=False,
        )
    )


def _get_openai_client() -> Optional[AsyncOpenAI]:
    """Return an AsyncOpenAI client when OPENAI_API_KEY is configured, else None."""
    api_key = (os.getenv("OPENAI_API_KEY") or "").strip()
    if not api_key or api_key == _OPENAI_PLACEHOLDER:
        return None
    return AsyncOpenAI(api_key=api_key)


def _get_client() -> Optional[genai.Client]:
    """Return a configured Gemini client, or None when running without GEMINI_API_KEY."""
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key or api_key == _GEMINI_PLACEHOLDER:
        return None
    return genai.Client(api_key=api_key)


def _extract_page_markers(policy_text: str) -> list[str]:
    """Extract unique [עמוד X] markers present in the policy text."""
    pages = re.findall(r"\[עמוד\s+\d+\]", policy_text)
    seen: list[str] = []
    for p in pages:
        if p not in seen:
            seen.append(p)
    return seen or ["[עמוד 1]"]


def _format_chunks_for_prompt(chunks: list[dict], fallback_text: str) -> str:
    """Format retrieved RAG chunks with their [עמוד X] markers."""
    if not chunks:
        return fallback_text
    return "\n\n".join(f"--- {c['page_tag']} ---\n{c['text']}" for c in chunks)


def _offline_extract_policy_identity(policy_text: str) -> PolicyIdentity:
    """Deterministic realistic fallback when no LLM API key is configured."""
    young_covered = "אינה כוללת" not in policy_text and "ללא נהג צעיר" not in policy_text
    return PolicyIdentity(
        policy_number="CF-IL-2025-88412",
        insurer_name="מגן ישראל ביטוח בע\"מ",
        policy_type=PolicyType.CAR,
        insured_name="דניאל זילבר",
        start_date=date(2025, 1, 1),
        expiration_date=date(2025, 12, 31),
        base_deductible_ils=1500.0,
        young_driver_covered=young_covered,
        young_driver_extra_deductible_ils=750.0 if young_covered else 0.0,
        max_coverage_limit_ils=180000.0,
        key_coverages=[
            "נזקי תאונה והתנגשות (מקיף)",
            "ביטוח צד ג' עד 1,000,000 ₪",
            "שמשות, גניבה ושירותי גרירה 24/7",
            "הרחבת נהג צעיר (גיל 21–23)",
        ],
        key_exclusions=[
            "נהיגה תחת השפעת אלכוהול או סמים",
            "נהיגה ללא רישיון נהיגה תקף",
            "נזק מכוון או שימוש למטרות מרוץ",
        ],
    )


def _offline_answer_coverage(context_text: str, question: str) -> LLMCoverageAnalysis:
    """Grounded Hebrew fallback answer citing actual page markers from retrieved chunks."""
    markers = _extract_page_markers(context_text)
    first_page = markers[0]
    second_page = markers[1] if len(markers) > 1 else first_page
    q_lower = question.lower()

    if "שכרות" in q_lower or "אלכוהול" in q_lower:
        excl_page = second_page
        current_page = first_page
        for line in context_text.splitlines():
            m = re.search(r"\[עמוד\s+\d+\]", line)
            if m:
                current_page = m.group(0)
            if "שכרות" in line or "אלכוהול" in line:
                excl_page = current_page
                break
        return LLMCoverageAnalysis(
            reasoning_steps="שלב 1: אותר סעיף חריג כללי לשכרות/אלכוהול. שלב 2: האירוע מוחרג במפורש.",
            is_covered_by_text=False,
            plain_hebrew_explanation=(
                "לפי סעיף החריגים בפוליסה, נזק שנגרם בעת נהיגה תחת השפעת אלכוהול או סמים "
                "אינו מכוסה כלל."
            ),
            cited_clauses=[f"{excl_page} חריג כללי: נהיגה בשכרות או תחת השפעת אלכוהול או סמים מוחרגת מכיסוי."],
            conditions_or_caveats=["החריג חל ללא תלות בגובה הנזק או בגיל הנהג."],
            confidence_score=0.95,
        )

    out_of_scope_terms = ("שיניים", "מזג אוויר", "טיסה", "קריפטו", "יאכטה")
    if any(term in q_lower for term in out_of_scope_terms) and not any(
        term in context_text.lower() for term in out_of_scope_terms
    ):
        return LLMCoverageAnalysis(
            reasoning_steps="שלב 1: בדיקת התאמה לנושא הפוליסה. שלב 2: הנושא המבוקש אינו מופיע בפוליסה כלל.",
            is_covered_by_text=False,
            plain_hebrew_explanation=(
                "הנושא המבוקש אינו מופיע ואינו מכוסה במסגרת פוליסה זו."
            ),
            cited_clauses=[],
            conditions_or_caveats=["לא נמצאו סעיפים בפוליסה המתייחסים לתחום זה."],
            confidence_score=0.95,
        )

    if "צעיר" in q_lower or "22" in q_lower or "21" in q_lower or "23" in q_lower:
        return LLMCoverageAnalysis(
            reasoning_steps="שלב 1: אותר כיסוי תאונה והתנגשות. שלב 2: אותרה הרחבת נהג צעיר בכפוף לתוספת השתתפות עצמית.",
            is_covered_by_text=True,
            plain_hebrew_explanation=(
                "הפוליסה כוללת הרחבה לנהג צעיר (מתחת לגיל 24) במקרה של תאונת פח או פגיעה ברכב חונה, "
                "בכפוף לתוספת השתתפות עצמית כפי שנקבע בדף הרשימה."
            ),
            cited_clauses=[
                f"{first_page} כיסוי נזקי תאונה והתנגשות לרכב המבוטח ולצד ג'.",
                f"{second_page} הרחבת נהג צעיר (מתחת לגיל 24) בתוקף בכפוף לתוספת השתתפות עצמית.",
            ],
            conditions_or_caveats=[
                "על הנהג להחזיק ברישיון נהיגה ישראלי תקף במועד האירוע.",
                "חלה תוספת השתתפות עצמית לנהג צעיר מעבר להשתתפות הבסיסית.",
            ],
            confidence_score=0.91,
        )

    top_snippet = ""
    for line in context_text.splitlines():
        cleaned = line.strip()
        if cleaned and not cleaned.startswith("---"):
            top_snippet = cleaned[:140]
            break

    grounded_clause = (
        f"{first_page} {top_snippet}"
        if top_snippet
        else f"{first_page} פרק א': כיסוי לנזק תאונתי לרכב המבוטח ולרכוש צד שלישי."
    )

    return LLMCoverageAnalysis(
        reasoning_steps="שלב 1: אותר סעיף כיסוי תואם בפוליסה. שלב 2: לא אותר חריג מהותי המונע כיסוי עקרוני.",
        is_covered_by_text=True,
        plain_hebrew_explanation=(
            "על פי נוסח הפוליסה, האירוע המפורט מכוסה במסגרת תנאי הפוליסה, "
            "בכפוף לתקרת הכיסוי, תקופת הביטוח ולהשתתפות העצמית."
        ),
        cited_clauses=[grounded_clause],
        conditions_or_caveats=[
            "יש לדווח על האירוע בהקדם ולצרף תיעוד ומסמכים תומכים.",
            "התשלום כפוף לתוקף הפוליסה במועד האירוע ולניכוי השתתפות עצמית.",
        ],
        confidence_score=0.88,
    )


def _offline_classify_claim(context_text: str, claim: ClaimTriageRequest) -> LLMClaimClassification:
    """Realistic Hebrew triage classification fallback when no LLM API key is configured."""
    markers = _extract_page_markers(context_text)
    cite_page = markers[0]
    desc = claim.incident_description

    if "שמש" in desc or "זכוכית" in desc:
        category = "שמשות"
    elif "גניב" in desc or "נגנב" in desc:
        category = "גניבה"
    else:
        category = "תאונת פח"

    required_docs = ["דוח שמאי", "צילום רישיון נהיגה", "תמונות מזירת האירוע"]
    if category == "גניבה" or "משטר" in desc or "פגע וברח" in desc:
        required_docs.append("אישור משטרה")

    attached_set = {doc.strip() for doc in claim.attached_documents}
    missing = [doc for doc in required_docs if doc not in attached_set]

    if missing:
        decision = TriageDecision.MISSING_DOCUMENTS
        ops_summary = (
            f"תביעת {category} בסכום מוערך של {claim.estimated_damage_ils:,.0f} ₪. "
            f"חסרים {len(missing)} מסמכים להשלמת התיק: {', '.join(missing)}."
        )
        customer_reply = (
            "שלום רב,\n"
            f"פנייתך בנושא {category} מתאריך {claim.incident_date.isoformat()} התקבלה במערכת CoverFlow. "
            f"כדי שנוכל להמשיך בטיפול המהיר בתביעה, אנא השלם את המסמכים הבאים: {', '.join(missing)}.\n"
            "בברכה, צוות התביעות."
        )
    elif claim.estimated_damage_ils > 100000:
        decision = TriageDecision.MANUAL_UNDERWRITER_REVIEW
        ops_summary = (
            f"תביעת {category} בהיקף גבוה ({claim.estimated_damage_ils:,.0f} ₪). "
            "כל המסמכים צורפו — מועבר לאישור חתם בכיר."
        )
        customer_reply = (
            "שלום רב,\n"
            f"תביעתך בנושא {category} התקבלה עם כלל המסמכים הנדרשים והועברה לבחינה מקצועית של חתם בכיר. "
            "נעדכנך בהקדם.\nבברכה, צוות התביעות."
        )
    else:
        decision = TriageDecision.APPROVED_FOR_PROCESSING
        ops_summary = (
            f"תביעת {category} תקינה להמשך טיפול ({claim.estimated_damage_ils:,.0f} ₪). "
            "כל מסמכי החובה צורפו."
        )
        customer_reply = (
            "שלום רב,\n"
            f"תודה על פנייתך. תביעתך בנושא {category} מתאריך {claim.incident_date.isoformat()} "
            "נקלטה עם כל המסמכים הנדרשים ואושרה להמשך טיפול שמאי ותשלום.\n"
            "בברכה, צוות התביעות."
        )

    return LLMClaimClassification(
        claim_category=category,
        recommended_decision=decision,
        missing_documents=missing,
        ops_internal_summary=ops_summary,
        customer_draft_reply=customer_reply,
        cited_policy_sections=[f"{cite_page} פרק כיסוי רכב ותנאי הגשת תביעה."],
        confidence_score=0.9,
    )


def _offline_analyze_cross_policies(policies_data: list[dict]) -> LLMCrossPolicyAnalysis:
    """Realistic Hebrew fallback for cross-policy overlap & gap analysis."""
    policy_numbers = [str(p["record"].policy_number) for p in policies_data]
    return LLMCrossPolicyAnalysis(
        overlaps=[
            PolicyOverlapItem(
                area="שמשות ושירותי דרך וגרירה 24/7",
                overlapping_policy_numbers=policy_numbers[:2],
                explanation=(
                    "שתי הפוליסות כוללות הרחבת שירותי גרירה, חילוץ ושבר שמשות ללא השתתפות עצמית. "
                    "ניתן לבטל את הכפל באחת מהפוליסות ולשמור על כיסוי מלא."
                ),
                estimated_annual_savings_ils=420.0,
            ),
            PolicyOverlapItem(
                area="כיסוי תאונות אישיות ואמבולטורי משלים",
                overlapping_policy_numbers=policy_numbers[:2],
                explanation=(
                    "זוהה כיסוי חופף חלקי להוצאות טיפול ראשוני לאחר תאונה בשתי הפוליסות."
                ),
                estimated_annual_savings_ils=360.0,
            ),
        ],
        coverage_gaps=[
            CoverageGapItem(
                area="הרחבת צד ג' מורחב לנזקי רכוש גבוהים",
                severity="high",
                explanation=(
                    "תקרת כיסוי צד ג' הקיימת עלולה שלא להספיק במקרה של פגיעה ברכבי יוקרה או תשתיות."
                ),
                recommendation="מומלץ לשקול הגדלת גבול אחריות צד ג' ל-2,000,000 ₪.",
            ),
            CoverageGapItem(
                area="כיסוי לרכב חלופי מיום האירוע הראשון",
                severity="medium",
                explanation="לא אותר כיסוי מפורש לרכב חלופי מיידי במקרה של השבתת רכב במוסך.",
                recommendation="בדוק הוספת הרחבת רכב חלופי או ביטול המתנה.",
            ),
        ],
        executive_summary_hebrew=(
            f"נותחו {len(policies_data)} פוליסות ({', '.join(policy_numbers)}). "
            "אותרו 2 כפילויות כיסוי מרכזיות בשירותי דרך/שמשות ובכיסוי משלים, "
            "לצד 2 פערי כיסוי הדורשים תשומת לב (בעיקר גבול אחריות צד ג' ורכב חלופי)."
        ),
        confidence_score=0.89,
    )


async def extract_text_with_vision(file_bytes: bytes, mime_type: str) -> str:
    """Extract Hebrew policy text from a scanned PDF or image via OpenAI/Gemini Vision or offline fallback."""
    prompt = (
        "חלץ את כל הטקסט מתוך מסמך הפוליסה הסרוק או התמונה שלפניך בעברית מדויקת. "
        "חלק את הפלט לעמודים באמצעות הכותרת '--- [עמוד 1] ---', '--- [עמוד 2] ---' וכן הלאה."
    )

    openai_client = _get_openai_client()
    if openai_client is not None:
        if mime_type not in ("image/png", "image/jpeg"):
            raise ValueError(
                "חילוץ OCR מ-PDF סרוק נתמך כרגע עם Gemini Vision בלבד. "
                "כאשר מוגדר OpenAI, אנא העלה תמונה (PNG או JPG) של עמודי הפוליסה."
            )
        b64_data = base64.b64encode(file_bytes).decode("utf-8")
        completion = await openai_client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime_type};base64,{b64_data}"},
                        },
                    ],
                }
            ],
            temperature=0.1,
        )
        _record_openai_usage(completion)
        return (completion.choices[0].message.content or "").strip()

    gemini_client = _get_client()
    if gemini_client is not None:
        response = await gemini_client.aio.models.generate_content(
            model=MODEL_NAME,
            contents=[
                prompt,
                types.Part.from_bytes(data=file_bytes, mime_type=mime_type),
            ],
            config=types.GenerateContentConfig(temperature=0.1),
        )
        _record_gemini_usage(response)
        return (response.text or "").strip()

    text = (
        "--- [עמוד 1] ---\n"
        f"[חילוץ OCR אופליין עבור קובץ {mime_type}]\n"
        "פוליסת ביטוח רכב מקיף מס' CF-IL-2025-88412, מגן ישראל ביטוח בע\"מ.\n"
        "כיסוי לנזקי תאונה, התנגשות וצד ג', השתתפות עצמית בסיסית 1,500 ש\"ח, "
        "הרחבת נהג צעיר בתוספת 750 ש\"ח."
    )
    _record_offline_usage(f"vision:{mime_type}:{len(file_bytes)}", text)
    return text


async def extract_policy_identity(policy_text: str) -> PolicyIdentity:
    """Extract structured PolicyIdentity from raw policy text via OpenAI, Gemini, or offline fallback."""
    prompt = (
        "אתה מומחה ביטוח ישראלי. חלץ את פרטי הפוליסה המובנים מהטקסט הבא בלבד. "
        "החזר תאריכים בפורמט YYYY-MM-DD, סכומים בשקלים, ורשימות קצרות וברורות בעברית.\n\n"
        f"טקסט הפוליסה:\n{policy_text}"
    )

    openai_client = _get_openai_client()
    if openai_client is not None:
        try:
            completion = await openai_client.beta.chat.completions.parse(
                model=OPENAI_MODEL,
                messages=[
                    {"role": "system", "content": "אתה מומחה ביטוח ישראלי המחלץ נתוני פוליסה מובנים."},
                    {"role": "user", "content": prompt},
                ],
                response_format=PolicyIdentity,
                temperature=0.1,
            )
            _record_openai_usage(completion)
            return completion.choices[0].message.parsed
        except Exception as exc:
            logger.warning("OpenAI extract_policy_identity failed, falling back: %s", exc)

    gemini_client = _get_client()
    if gemini_client is not None:
        try:
            response = await gemini_client.aio.models.generate_content(
                model=MODEL_NAME,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=PolicyIdentity,
                    temperature=0.1,
                ),
            )
            _record_gemini_usage(response)
            return PolicyIdentity.model_validate_json(response.text)
        except Exception as exc:
            logger.warning("Gemini extract_policy_identity failed, falling back: %s", exc)

    identity = _offline_extract_policy_identity(policy_text)
    _record_offline_usage(policy_text, identity.model_dump_json())
    return identity


async def answer_coverage_question(
    policy_text: str,
    question: str,
    policy_identity: Optional[PolicyIdentity] = None,
) -> LLMCoverageAnalysis:
    """Answer a coverage question using RAG chunks, CoT reasoning, and verified [עמוד X] citations."""
    chunks = retrieve_relevant_chunks(policy_text, question, top_k=5)
    context_text = _format_chunks_for_prompt(chunks, policy_text)

    identity_block = ""
    if policy_identity is not None:
        identity_block = (
            "פרטי תעודת זהות פוליסה מאומתים:\n"
            f"- סוג פוליסה: {policy_identity.policy_type.value}\n"
            f"- תקופת ביטוח: {policy_identity.start_date.isoformat()} עד {policy_identity.expiration_date.isoformat()}\n"
            f"- השתתפות עצמית בסיסית: {policy_identity.base_deductible_ils:,.0f} ₪\n"
            f"- כיסוי נהג צעיר (< 24): {'כן' if policy_identity.young_driver_covered else 'לא'}\n\n"
        )

    prompt = (
        "אתה עוזר ביטוח ישראלי. ענה על שאלת המבוטח אך ורק על בסיס הקטעים הרלוונטיים מהפוליסה שלהלן.\n"
        "כללים מחייבים:\n"
        "1. ב-reasoning_steps: נתח צעד-אחר-צעד (1. מה סוג האירוע, 2. איזה סעיף כיסוי רלוונטי, 3. האם קיים חריג מהותי) לפני שאתה קובע is_covered_by_text.\n"
        "2. ב-cited_clauses: חובה להתחיל כל פריט בתגית [עמוד X] ולאחריה להעתיק ציטוט מדויק מילה-במילה (תת-מחרוזת זהה לחלוטין) מתוך קטעי הפוליסה שסופקו, ללא פרפראזה וללא שינוי מילים.\n"
        "3. כללי הכרעה עבור is_covered_by_text (כיסוי טקסטואלי עקרוני בלבד):\n"
        "   - החזר true אם סוג האירוע מכוסה עקרונית לפי סעיפי הפוליסה, גם אם קיימים בפוליסה תנאים כמותיים, תקרת כיסוי מקסימלית או תנאים תלויי-זמן כמו תאריכי תוקף, תקופת אכשרה, גיל נהג או גובה השתתפות עצמית (שכן תנאים ותקרות אלה מחושבים בנפרד במנוע החוקים הדטרמיניסטי).\n"
        "   - החזר false אך ורק אם האירוע עצמו מוחרג במפורש מבחינה מהותית בטקסט הפוליסה (למשל נהיגה בשכרות/סמים, נזק במתכוון, או תחום שאינו כלול בפוליסה).\n"
        "4. אם הכיסוי אינו מופיע בקטעים, ציין זאת במפורש.\n\n"
        f"{identity_block}"
        f"קטעים רלוונטיים מהפוליסה:\n{context_text}\n\n"
        f"שאלת המבוטח: {question}"
    )

    analysis: Optional[LLMCoverageAnalysis] = None
    openai_client = _get_openai_client()
    if openai_client is not None:
        try:
            completion = await openai_client.beta.chat.completions.parse(
                model=OPENAI_MODEL,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "אתה עוזר ביטוח ישראלי המשיב בעברית. "
                            "ב-cited_clauses העתק תמיד תת-מחרוזת מדויקת מילה-במילה מתוך הטקסט בפורמט '[עמוד X] <ציטוט מדויק>'. "
                            "השדה is_covered_by_text מייצג כיסוי טקסטואלי עקרוני בלבד: החזר true גם אם יש תנאי תוקף, תקופת אכשרה או גיל נהג (הנבדקים במנוע הדטרמיניסטי), והחזר false רק אם האירוע מוחרג מהותית בטקסט (כגון נהיגה בשכרות/סמים)."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                response_format=_LLMCoverageSchema,
                temperature=0.1,
            )
            _record_openai_usage(completion)
            parsed = completion.choices[0].message.parsed
            analysis = LLMCoverageAnalysis(**parsed.model_dump())
        except Exception as exc:
            logger.warning("OpenAI answer_coverage_question failed, falling back: %s", exc)

    if analysis is None:
        gemini_client = _get_client()
        if gemini_client is not None:
            try:
                response = await gemini_client.aio.models.generate_content(
                    model=MODEL_NAME,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=_LLMCoverageSchema,
                        temperature=0.1,
                    ),
                )
                _record_gemini_usage(response)
                parsed = _LLMCoverageSchema.model_validate_json(response.text)
                analysis = LLMCoverageAnalysis(**parsed.model_dump())
            except Exception as exc:
                logger.warning("Gemini answer_coverage_question failed, falling back: %s", exc)

    if analysis is None:
        analysis = _offline_answer_coverage(context_text, question)
        _record_offline_usage(f"{context_text}\n{question}", analysis.model_dump_json())

    analysis.verified_citations = verify_citations(policy_text, analysis.cited_clauses)
    return analysis


async def classify_claim_triage(
    policy_text: str, claim: ClaimTriageRequest
) -> LLMClaimClassification:
    """Classify an incoming claim using RAG-retrieved policy chunks."""
    chunks = retrieve_relevant_chunks(policy_text, claim.incident_description, top_k=5)
    context_text = _format_chunks_for_prompt(chunks, policy_text)
    prompt = (
        "אתה מערכת מיון תביעות (Claims Triage) של חברת ביטוח ישראלית. "
        "נתח את פרטי התביעה מול הקטעים הרלוונטיים מהפוליסה, זהה מסמכים חסרים מתוך המסמכים שצורפו, "
        "צטט סעיפים בפורמט [עמוד X], ונסח תקציר לתפעול והודעה אמפתית בעברית ללקוח.\n\n"
        f"קטעים רלוונטיים מהפוליסה:\n{context_text}\n\n"
        f"פרטי התביעה:\n"
        f"- תאריך אירוע: {claim.incident_date.isoformat()}\n"
        f"- תיאור: {claim.incident_description}\n"
        f"- גיל נהג: {claim.driver_age}\n"
        f"- נזק מוערך (₪): {claim.estimated_damage_ils}\n"
        f"- מסמכים שצורפו: {claim.attached_documents}\n"
    )

    openai_client = _get_openai_client()
    if openai_client is not None:
        try:
            completion = await openai_client.beta.chat.completions.parse(
                model=OPENAI_MODEL,
                messages=[
                    {"role": "system", "content": "אתה מערכת מיון תביעות ביטוח (Claims Triage) בישראל."},
                    {"role": "user", "content": prompt},
                ],
                response_format=LLMClaimClassification,
                temperature=0.1,
            )
            _record_openai_usage(completion)
            return completion.choices[0].message.parsed
        except Exception as exc:
            logger.warning("OpenAI classify_claim_triage failed, falling back: %s", exc)

    gemini_client = _get_client()
    if gemini_client is not None:
        try:
            response = await gemini_client.aio.models.generate_content(
                model=MODEL_NAME,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=LLMClaimClassification,
                    temperature=0.1,
                ),
            )
            _record_gemini_usage(response)
            return LLMClaimClassification.model_validate_json(response.text)
        except Exception as exc:
            logger.warning("Gemini classify_claim_triage failed, falling back: %s", exc)

    classification = _offline_classify_claim(context_text, claim)
    _record_offline_usage(
        f"{context_text}\n{claim.incident_description}",
        classification.model_dump_json(),
    )
    return classification


async def analyze_cross_policies(
    policies_data: list[dict],
) -> LLMCrossPolicyAnalysis:
    """Analyze overlaps and coverage gaps across multiple policies."""
    formatted_policies: list[str] = []
    for item in policies_data:
        rec = item["record"]
        text_snippet = (item["raw_text"] or "")[:4000]
        formatted_policies.append(
            f"=== פוליסה #{rec.id} | מס' {rec.policy_number} | {rec.insurer_name} | סוג: {rec.policy_type.value} ===\n"
            f"כיסויים: {rec.key_coverages}\n"
            f"חריגים: {rec.key_exclusions}\n"
            f"טקסט מקור:\n{text_snippet}"
        )

    prompt = (
        "אתה יועץ ביטוח בכיר המבצע ניתוח תיק פוליסות ישראלי. "
        "אל תסווג מעשים בלתי חוקיים או חריגים סטטוטוריים (כמו נהיגה בשכרות/סמים, נזק במתכוון או מרוצים) כפערי כיסוי, "
        "ואל תמליץ לקנות להם הרחבות. התמקד רק בפערי כיסוי ביטוחיים אמיתיים כמו גבול צד ג', רכב חלופי, שמשות וגרירה או כיסוי אמבולטורי.\n"
        "השווה בין הפוליסות שלהלן וזהה:\n"
        "1. כפילויות ביטוחיות (overlaps) עם הערכת חיסכון שנתי סבירה בשקלים.\n"
        "2. פערי כיסוי וסיכונים (coverage_gaps) עם רמת חומרה (high/medium/low) והמלצה מעשית.\n"
        "3. סיכום מנהלים קצר וברור בעברית.\n\n"
        + "\n\n".join(formatted_policies)
    )

    openai_client = _get_openai_client()
    if openai_client is not None:
        try:
            completion = await openai_client.beta.chat.completions.parse(
                model=OPENAI_MODEL,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "אתה יועץ ביטוח בכיר המנתח כפילויות ופערי כיסוי. "
                            "אל תסווג מעשים בלתי חוקיים או חריגים סטטוטוריים (כמו נהיגה בשכרות/סמים, נזק במתכוון או מרוצים) כפערי כיסוי, "
                            "ואל תמליץ לקנות להם הרחבות. התמקד רק בפערי כיסוי ביטוחיים אמיתיים כמו גבול צד ג', רכב חלופי, שמשות וגרירה או כיסוי אמבולטורי."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                response_format=LLMCrossPolicyAnalysis,
                temperature=0.1,
            )
            _record_openai_usage(completion)
            return completion.choices[0].message.parsed
        except Exception as exc:
            logger.warning("OpenAI analyze_cross_policies failed, falling back: %s", exc)

    gemini_client = _get_client()
    if gemini_client is not None:
        try:
            response = await gemini_client.aio.models.generate_content(
                model=MODEL_NAME,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=LLMCrossPolicyAnalysis,
                    temperature=0.1,
                ),
            )
            _record_gemini_usage(response)
            return LLMCrossPolicyAnalysis.model_validate_json(response.text)
        except Exception as exc:
            logger.warning("Gemini analyze_cross_policies failed, falling back: %s", exc)

    analysis = _offline_analyze_cross_policies(policies_data)
    _record_offline_usage(
        "\n".join(str(p.get("raw_text", ""))[:500] for p in policies_data),
        analysis.model_dump_json(),
    )
    return analysis
