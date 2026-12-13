import asyncio
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from app.calculator import evaluate_deterministic_rules
from app.llm_service import _LLMCoverageSchema, answer_coverage_question
from app.main import app
from app.schemas import PolicyIdentity, PolicyType

SAMPLE_POLICY_TEXT = (
    "--- [עמוד 1] ---\n"
    "כיסוי לנזקי תאונה והתנגשות לרכב המבוטח. השתתפות עצמית בסיסית 1,500 ש\"ח.\n"
    "--- [עמוד 2] ---\n"
    "הרחבת נהג צעיר בתוקף בתוספת 750 ש\"ח.\n"
)


def _car_policy(
    *,
    young_driver_covered: bool = True,
    max_coverage_limit_ils: float = 100000.0,
) -> PolicyIdentity:
    return PolicyIdentity(
        policy_number="EXP-2025-100",
        insurer_name="מגן ישראל ביטוח",
        policy_type=PolicyType.CAR,
        insured_name="דניאל זילבר",
        start_date=date(2025, 1, 1),
        expiration_date=date(2025, 12, 31),
        base_deductible_ils=1500.0,
        young_driver_covered=young_driver_covered,
        young_driver_extra_deductible_ils=750.0,
        max_coverage_limit_ils=max_coverage_limit_ils,
        key_coverages=["מקיף", "צד ג'"],
        key_exclusions=["נהיגה בשכרות"],
    )


def test_calculator_standard_deductible_calculation_steps() -> None:
    policy = _car_policy()
    result = evaluate_deterministic_rules(
        policy,
        incident_date=date(2025, 6, 1),
        driver_age=32,
        estimated_damage_ils=10000.0,
    )
    assert result.calculated_deductible_ils == 1500.0
    assert result.estimated_insurer_payout_ils == 8500.0
    assert len(result.calculation_steps) >= 4
    joined = "\n".join(result.calculation_steps)
    assert "השתתפות עצמית בסיסית" in joined
    assert "8,500.00" in joined


def test_calculator_young_driver_extra_in_calculation_steps() -> None:
    policy = _car_policy(young_driver_covered=True)
    result = evaluate_deterministic_rules(
        policy,
        incident_date=date(2025, 6, 1),
        driver_age=22,
        estimated_damage_ils=10000.0,
    )
    assert result.calculated_deductible_ils == 2250.0
    assert result.estimated_insurer_payout_ils == 7750.0
    assert any("נהג צעיר" in step and "750" in step for step in result.calculation_steps)


def test_calculator_coverage_cap_in_calculation_steps() -> None:
    policy = _car_policy(max_coverage_limit_ils=50000.0)
    result = evaluate_deterministic_rules(
        policy,
        incident_date=date(2025, 6, 1),
        driver_age=35,
        estimated_damage_ils=90000.0,
    )
    assert result.estimated_insurer_payout_ils == 50000.0
    assert any("תקרת כיסוי מקסימלית" in step for step in result.calculation_steps)


def test_calculator_hard_stop_resets_payout_and_explains() -> None:
    policy = _car_policy()
    result = evaluate_deterministic_rules(
        policy,
        incident_date=date(2026, 3, 1),
        driver_age=35,
        estimated_damage_ils=15000.0,
    )
    assert result.is_policy_active_on_date is False
    assert result.estimated_insurer_payout_ils == 0.0
    assert any("אינה בתוקף" in step for step in result.calculation_steps)


def test_answer_coverage_with_identity_offline_and_mocked_openai(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    policy = _car_policy()

    offline_res = asyncio.run(
        answer_coverage_question(
            SAMPLE_POLICY_TEXT,
            "האם יש כיסוי לנהג בן 22?",
            policy_identity=policy,
        )
    )
    assert offline_res.reasoning_steps
    assert offline_res.is_covered_by_text is True

    class _FakeOpenAIClient:
        class beta:
            class chat:
                class completions:
                    @staticmethod
                    async def parse(**_kwargs):
                        parsed = _LLMCoverageSchema(
                            reasoning_steps="שלב 1: תאונה מכוסה. שלב 2: נהג צעיר כלול.",
                            is_covered_by_text=True,
                            plain_hebrew_explanation="קיים כיסוי לתאונה כולל נהג צעיר.",
                            cited_clauses=[
                                "[עמוד 1] כיסוי לנזקי תאונה והתנגשות לרכב המבוטח."
                            ],
                            conditions_or_caveats=["כפוף לתוספת השתתפות עצמית."],
                            confidence_score=0.94,
                        )
                        return SimpleNamespace(
                            choices=[SimpleNamespace(message=SimpleNamespace(parsed=parsed))],
                            usage=SimpleNamespace(prompt_tokens=120, completion_tokens=60),
                        )

    monkeypatch.setattr("app.llm_service._get_openai_client", lambda: _FakeOpenAIClient())
    mocked_res = asyncio.run(
        answer_coverage_question(
            SAMPLE_POLICY_TEXT,
            "האם יש כיסוי לתאונה?",
            policy_identity=policy,
        )
    )
    assert "שלב 1" in mocked_res.reasoning_steps
    assert mocked_res.verified_citations[0]["text_verified"] is True


def test_llm_resilience_timeout_falls_back_to_offline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _FailingOpenAIClient:
        class beta:
            class chat:
                class completions:
                    @staticmethod
                    async def parse(**_kwargs):
                        raise TimeoutError("Simulated OpenAI timeout")

    monkeypatch.setattr("app.llm_service._get_openai_client", lambda: _FailingOpenAIClient())
    res = asyncio.run(
        answer_coverage_question(
            SAMPLE_POLICY_TEXT,
            "האם יש כיסוי לתאונה?",
            policy_identity=_car_policy(),
        )
    )
    assert res.plain_hebrew_explanation
    assert res.reasoning_steps


def test_api_ask_missing_warnings_and_triage_missing_docs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "exp_api.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))

    with TestClient(app) as client:
        policy = client.get("/api/policies").json()[0]

        ask_resp = client.post(
            f"/api/policies/{policy['id']}/ask",
            json={"question": "האם יש כיסוי לתאונה?"},
        )
        assert ask_resp.status_code == 200
        fin = ask_resp.json()["financials"]
        assert len(fin["missing_context_warnings"]) >= 2
        assert len(fin["calculation_steps"]) >= 1

        triage_resp = client.post(
            "/api/claims/triage",
            json={
                "policy_id": policy["id"],
                "incident_date": policy["start_date"],
                "incident_description": "תאונת פח בחניה",
                "driver_age": 30,
                "estimated_damage_ils": 7000.0,
                "attached_documents": ["צילום רישיון נהיגה"],
            },
        )
        assert triage_resp.status_code == 200
        triage = triage_resp.json()
        assert "דוח שמאי" in triage["classification"]["missing_documents"]
        assert triage["classification"]["customer_draft_reply"]
        assert len(triage["financials"]["calculation_steps"]) >= 3
