import asyncio
from datetime import date
import json
from pathlib import Path
import time
from typing import Optional

from app.calculator import evaluate_deterministic_rules
from app.llm_service import answer_coverage_question
from app.rag_service import retrieve_relevant_chunks
from app.schemas import PolicyIdentity

DEFAULT_DATASET_PATH = Path(__file__).parent / "eval_dataset.json"
DEFAULT_REPORT_PATH = Path(__file__).parent / "latest_eval_report.json"


async def run_evaluation(
    dataset_path: Optional[Path] = None,
    save_report: bool = True,
) -> dict:
    """Run quantitative RAG, deterministic rule, and LLM citation evaluation."""
    target_path = dataset_path or DEFAULT_DATASET_PATH
    cases = json.loads(target_path.read_text(encoding="utf-8"))

    total_cases = len(cases)
    rag_hits = 0
    deterministic_hits = 0
    citation_hits = 0
    coverage_hits = 0
    latencies_ms: list[int] = []
    case_results: list[dict] = []

    for case in cases:
        started = time.perf_counter()
        policy = PolicyIdentity.model_validate(case["policy_identity"])
        expected = case["expected"]

        # 1. RAG Recall@3
        chunks = retrieve_relevant_chunks(
            case["policy_text"], case["question"], top_k=3
        )
        retrieved_pages = [c["page_num"] for c in chunks]
        rag_hit = expected["expected_page_number"] in retrieved_pages
        if rag_hit:
            rag_hits += 1

        # 2. Deterministic Rule Accuracy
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
        actual_hard_stop = fin.hard_stop_reason is not None
        det_hit = (
            actual_hard_stop == expected["expected_hard_stop"]
            and fin.calculated_deductible_ils == expected["expected_deductible_ils"]
            and fin.estimated_insurer_payout_ils == expected["expected_payout_ils"]
        )
        if det_hit:
            deterministic_hits += 1

        # 3. LLM & Citation Accuracy
        analysis = await answer_coverage_question(
            case["policy_text"], case["question"], policy_identity=policy
        )
        citation_verified = any(
            vc.get("page_found") and vc.get("text_verified")
            for vc in analysis.verified_citations
        )
        if citation_verified:
            citation_hits += 1

        cov_hit = analysis.is_covered_by_text == expected["expected_is_covered"]
        if cov_hit:
            coverage_hits += 1

        latency_ms = int((time.perf_counter() - started) * 1000)
        latencies_ms.append(latency_ms)

        case_results.append(
            {
                "case_id": case["case_id"],
                "category": case["category"],
                "rag_hit": rag_hit,
                "retrieved_pages": retrieved_pages,
                "deterministic_hit": det_hit,
                "citation_verified": citation_verified,
                "coverage_hit": cov_hit,
                "latency_ms": latency_ms,
            }
        )

    report = {
        "total_cases": total_cases,
        "rag_recall_at_k": round(rag_hits / total_cases, 4) if total_cases else 0.0,
        "deterministic_accuracy": (
            round(deterministic_hits / total_cases, 4) if total_cases else 0.0
        ),
        "citation_verification_rate": (
            round(citation_hits / total_cases, 4) if total_cases else 0.0
        ),
        "llm_coverage_accuracy": (
            round(coverage_hits / total_cases, 4) if total_cases else 0.0
        ),
        "avg_latency_ms": (
            round(sum(latencies_ms) / total_cases, 2) if total_cases else 0.0
        ),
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
    print("=== CoverFlow AI Evaluation Report ===")
    print(f"Total Cases:                {report['total_cases']}")
    print(f"RAG Recall@3:               {report['rag_recall_at_k'] * 100:.1f}%")
    print(f"Deterministic Rule Acc:     {report['deterministic_accuracy'] * 100:.1f}%")
    print(
        f"Citation Verification Rate: {report['citation_verification_rate'] * 100:.1f}%"
    )
    print(f"LLM Coverage Accuracy:      {report['llm_coverage_accuracy'] * 100:.1f}%")
    print(f"Avg Latency:                {report['avg_latency_ms']} ms")
    print(f"Report saved to:            {DEFAULT_REPORT_PATH}")


if __name__ == "__main__":
    main()

