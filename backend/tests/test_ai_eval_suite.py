import asyncio
import json

import pytest

from app.schemas import PolicyIdentity
from evals.run_eval import DEFAULT_DATASET_PATH, run_evaluation


def test_eval_dataset_schema_validity() -> None:
    raw_cases = json.loads(DEFAULT_DATASET_PATH.read_text(encoding="utf-8"))
    assert len(raw_cases) == 12

    seen_ids: set[str] = set()
    for case in raw_cases:
        assert case["case_id"] not in seen_ids
        seen_ids.add(case["case_id"])
        assert case["category"] in {"car", "apartment", "health"}
        PolicyIdentity.model_validate(case["policy_identity"])
        expected = case["expected"]
        assert "expected_page_number" in expected
        assert "expected_is_covered" in expected
        assert "expected_hard_stop" in expected
        assert "expected_deductible_ils" in expected
        assert "expected_payout_ils" in expected


def test_eval_suite_meets_quality_thresholds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    report = asyncio.run(run_evaluation(save_report=False))

    assert report["total_cases"] == 12
    assert report["deterministic_accuracy"] == 1.0
    assert report["rag_recall_at_k"] >= 0.85
    assert report["citation_verification_rate"] >= 0.85

