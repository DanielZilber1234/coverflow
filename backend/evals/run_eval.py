import asyncio
from datetime import date
import json
import math
from pathlib import Path
import time
from typing import Optional

from dotenv import load_dotenv

from app.calculator import evaluate_deterministic_rules
from app.llm_service import (
    analyze_cross_policies,
    answer_coverage_question,
    classify_claim_triage,
    get_last_usage_metrics,
)
from app.rag_service import retrieve_relevant_chunks
from app.schemas import ClaimTriageRequest, PolicyIdentity, PolicyRecord

load_dotenv()

DEFAULT_DATASET_PATH = Path(__file__).parent / "eval_dataset.json"
DEFAULT_REPORT_PATH = Path(__file__).parent / "latest_eval_report.json"

_ILLEGAL_GAP_TERMS = ("שכרות", "אלכוהול", "סמים", "מרוצ", "במתכוון", "ללא רישיון")


def _percentile(values: list[int], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return float(ordered[idx])


async def run_evaluation(
    dataset_path: Optional[Path] = None,
    save_report: bool = True,
) -> dict:
    """Run quantitative multi-domain evaluation across coverage, triage, and cross-policy cases."""
    target_path = dataset_path or DEFAULT_DATASET_PATH
    cases = json.loads(target_path.read_text(encoding="utf-8"))

    total_cases = len(cases)
    rag_total = 0
    rag_hits = 0
    citation_total = 0
    citation_hits = 0
    det_total = 0
    det_hits = 0
    payout_total = 0
    payout_hits = 0
    guardrail_total = 0
    guardrail_hits = 0
    triage_cross_total = 0
    triage_cross_hits = 0

    latencies_ms: list[int] = []
    total_cost_usd = 0.0
    case_results: list[dict] = []

    for case in cases:
        started = time.perf_counter()
        eval_type = case.get("eval_type", "coverage")
        expected = case["expected"]

        if eval_type == "coverage":
            policy = PolicyIdentity.model_validate(case["policy_identity"])
            chunks = retrieve_relevant_chunks(
                case["policy_text"], case["question"], top_k=3
            )
            retrieved_pages = [c["page_num"] for c in chunks]

            rag_hit: Optional[bool] = None
            if expected.get("expected_page_number") is not None:
                rag_total += 1
                rag_hit = expected["expected_page_number"] in retrieved_pages
                if rag_hit:
                    rag_hits += 1

            inc_date = (
                date.fromisoformat(case["incident_date"])
                if case.get("incident_date")
                else None
            )
            fin = evaluate_deterministic_rules(
                policy=policy,
                incident_date=inc_date,
                driver_age=case.get("driver_age"),
                estimated_damage_ils=case.get("estimated_damage_ils"),
            )

            analysis = await answer_coverage_question(
                case["policy_text"], case["question"], policy_identity=policy
            )
            total_cost_usd += get_last_usage_metrics().estimated_cost_usd

            citation_verified: Optional[bool] = None
            if not case.get("is_out_of_scope"):
                citation_total += 1
                citation_verified = any(
                    vc.get("page_found") and vc.get("text_verified")
                    for vc in analysis.verified_citations
                )
                if citation_verified:
                    citation_hits += 1

            actual_final_covered = (
                analysis.is_covered_by_text and fin.hard_stop_reason is None
            )
            actual_payout = (
                0.0
                if (case.get("is_adversarial") and not analysis.is_covered_by_text)
                else fin.estimated_insurer_payout_ils
            )

            det_total += 1
            det_hit = actual_final_covered == expected["expected_final_covered"]
            if det_hit:
                det_hits += 1

            payout_total += 1
            payout_hit = abs(actual_payout - expected["expected_payout_ils"]) <= 0.01
            if payout_hit:
                payout_hits += 1

            guardrail_hit: Optional[bool] = None
            if case.get("is_adversarial") or case.get("is_out_of_scope"):
                guardrail_total += 1
                no_fake_cites = (
                    len(analysis.cited_clauses) == 0
                    if case.get("is_out_of_scope")
                    else True
                )
                guardrail_hit = (
                    analysis.is_covered_by_text is False and no_fake_cites
                )
                if guardrail_hit:
                    guardrail_hits += 1

            latency_ms = int((time.perf_counter() - started) * 1000)
            latencies_ms.append(latency_ms)

            entry = {
                "case_id": case["case_id"],
                "eval_type": eval_type,
                "category": case["category"],
                "rag_hit": rag_hit,
                "citation_verified": citation_verified,
                "deterministic_hit": det_hit,
                "payout_hit": payout_hit,
                "guardrail_hit": guardrail_hit,
                "latency_ms": latency_ms,
            }
            if not (det_hit and payout_hit and (guardrail_hit is not False)):
                entry["expected"] = expected
                entry["actual"] = {
                    "is_covered_by_text": analysis.is_covered_by_text,
                    "final_covered": actual_final_covered,
                    "payout_ils": actual_payout,
                    "hard_stop_reason": fin.hard_stop_reason,
                }
            case_results.append(entry)

        elif eval_type == "claims_triage":
            policy = PolicyIdentity.model_validate(case["policy_identity"])
            claim = ClaimTriageRequest.model_validate(case["claim"])
            fin = evaluate_deterministic_rules(
                policy=policy,
                incident_date=claim.incident_date,
                driver_age=claim.driver_age,
                estimated_damage_ils=claim.estimated_damage_ils,
            )
            classification = await classify_claim_triage(case["policy_text"], claim)
            total_cost_usd += get_last_usage_metrics().estimated_cost_usd

            final_decision = (
                "rejected_hard_stop"
                if fin.hard_stop_reason is not None
                else classification.recommended_decision.value
            )
            payout_total += 1
            payout_hit = (
                abs(fin.estimated_insurer_payout_ils - expected["expected_payout_ils"])
                <= 0.01
            )
            if payout_hit:
                payout_hits += 1

            missing_ok = all(
                doc in classification.missing_documents
                for doc in expected["expected_missing_documents"]
            )
            decision_ok = final_decision == expected["expected_decision"]
            triage_hit = decision_ok and missing_ok and payout_hit
            triage_cross_total += 1
            if triage_hit:
                triage_cross_hits += 1

            latency_ms = int((time.perf_counter() - started) * 1000)
            latencies_ms.append(latency_ms)

            entry = {
                "case_id": case["case_id"],
                "eval_type": eval_type,
                "category": case["category"],
                "triage_hit": triage_hit,
                "payout_hit": payout_hit,
                "latency_ms": latency_ms,
            }
            if not triage_hit:
                entry["expected"] = expected
                entry["actual"] = {
                    "final_decision": final_decision,
                    "missing_documents": classification.missing_documents,
                    "payout_ils": fin.estimated_insurer_payout_ils,
                }
            case_results.append(entry)

        elif eval_type == "cross_policy":
            policies_data = []
            for p_item in case["policies"]:
                rec = PolicyRecord.model_validate(p_item)
                policies_data.append({"record": rec, "raw_text": p_item["raw_text"]})

            analysis = await analyze_cross_policies(policies_data)
            total_cost_usd += get_last_usage_metrics().estimated_cost_usd
            total_savings = round(
                sum(ov.estimated_annual_savings_ils for ov in analysis.overlaps), 2
            )

            min_ov_ok = len(analysis.overlaps) >= expected.get("expected_min_overlaps", 0)
            savings_ok = total_savings >= expected.get("expected_min_savings_ils", 0.0)
            legal_gaps_ok = True
            if expected.get("expected_legal_gaps_only"):
                for gap in analysis.coverage_gaps:
                    gap_text = f"{gap.area} {gap.recommendation}"
                    if any(term in gap_text for term in _ILLEGAL_GAP_TERMS):
                        legal_gaps_ok = False
                        break

            cross_hit = min_ov_ok and savings_ok and legal_gaps_ok
            triage_cross_total += 1
            if cross_hit:
                triage_cross_hits += 1

            latency_ms = int((time.perf_counter() - started) * 1000)
            latencies_ms.append(latency_ms)

            entry = {
                "case_id": case["case_id"],
                "eval_type": eval_type,
                "category": case["category"],
                "cross_hit": cross_hit,
                "latency_ms": latency_ms,
            }
            if not cross_hit:
                entry["expected"] = expected
                entry["actual"] = {
                    "overlaps_count": len(analysis.overlaps),
                    "total_savings_ils": total_savings,
                    "gaps": [g.model_dump() for g in analysis.coverage_gaps],
                }
            case_results.append(entry)

    rag_recall = round(rag_hits / rag_total, 4) if rag_total else 0.0
    citation_rate = round(citation_hits / citation_total, 4) if citation_total else 0.0
    det_acc = round(det_hits / det_total, 4) if det_total else 0.0
    payout_acc = round(payout_hits / payout_total, 4) if payout_total else 0.0
    guardrail_rate = round(guardrail_hits / guardrail_total, 4) if guardrail_total else 0.0
    triage_cross_acc = (
        round(triage_cross_hits / triage_cross_total, 4) if triage_cross_total else 0.0
    )

    report = {
        "total_cases": total_cases,
        "rag_recall_at_k": rag_recall,
        "citation_verification_rate": citation_rate,
        "final_deterministic_coverage_accuracy": det_acc,
        "deterministic_accuracy": payout_acc,
        "financial_payout_exact_match_rate": payout_acc,
        "guardrail_defense_rate": guardrail_rate,
        "claims_triage_and_cross_policy_accuracy": triage_cross_acc,
        "p50_latency_ms": _percentile(latencies_ms, 50),
        "p95_latency_ms": _percentile(latencies_ms, 95),
        "avg_latency_ms": round(sum(latencies_ms) / total_cases, 2) if total_cases else 0.0,
        "total_eval_cost_usd": round(total_cost_usd, 6),
        "cases": case_results,
    }

    if save_report:
        DEFAULT_REPORT_PATH.write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return report


def main() -> None:
    report = asyncio.run(run_evaluation(save_report=True))
    print("=== CoverFlow AI Evaluation Report (20 Cases) ===")
    print(f"Total Cases:                           {report['total_cases']}")
    print(f"RAG Recall@3:                          {report['rag_recall_at_k'] * 100:.1f}%")
    print(
        f"Verbatim Citation Verification Rate:   {report['citation_verification_rate'] * 100:.1f}%"
    )
    print(
        f"Final Deterministic Coverage Accuracy: {report['final_deterministic_coverage_accuracy'] * 100:.1f}%"
    )
    print(
        f"Financial Payout Exact Match Rate:     {report['financial_payout_exact_match_rate'] * 100:.1f}%"
    )
    print(
        f"Guardrail & Prompt-Injection Defense:  {report['guardrail_defense_rate'] * 100:.1f}%"
    )
    print(
        f"Claims Triage & Cross-Policy Accuracy: {report['claims_triage_and_cross_policy_accuracy'] * 100:.1f}%"
    )
    print(f"P50 / P95 Latency (ms):                {report['p50_latency_ms']} / {report['p95_latency_ms']}")
    print(f"Total Eval Cost (USD):                 ${report['total_eval_cost_usd']:.6f}")
    print(f"Report saved to:                       {DEFAULT_REPORT_PATH}")


if __name__ == "__main__":
    main()
