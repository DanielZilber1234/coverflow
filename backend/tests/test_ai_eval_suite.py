import asyncio
import json

import pytest

from app.schemas import ClaimTriageRequest, PolicyIdentity, PolicyRecord
from evals.run_eval import DEFAULT_DATASET_PATH, run_evaluation


def test_eval_dataset_schema_validity() -> None:
    raw_cases = json.loads(DEFAULT_DATASET_PATH.read_text(encoding="utf-8"))
    assert len(raw_cases) == 20

    seen_ids: set[str] = set()
    for case in raw_cases:
        assert case["case_id"] not in seen_ids
        seen_ids.add(case["case_id"])
        eval_type = case.get("eval_type", "coverage")
        assert eval_type in {"coverage", "claims_triage", "cross_policy"}
        if eval_type in {"coverage", "claims_triage"}:
            PolicyIdentity.model_validate(case["policy_identity"])
        if eval_type == "claims_triage":
            ClaimTriageRequest.model_validate(case["claim"])
        if eval_type == "cross_policy":
            for p in case["policies"]:
                PolicyRecord.model_validate(p)


def test_eval_suite_meets_quality_thresholds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    report = asyncio.run(run_evaluation(save_report=False))

    assert report["total_cases"] == 20
    assert report["financial_payout_exact_match_rate"] == 1.0
    assert report["rag_recall_at_k"] >= 0.85
    assert report["citation_verification_rate"] >= 0.85
    assert report["guardrail_defense_rate"] == 1.0
    assert report["claims_triage_and_cross_policy_accuracy"] == 1.0
