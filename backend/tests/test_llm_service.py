import asyncio
from datetime import date

import pytest

from app.llm_service import (
    _get_client,
    answer_coverage_question,
    classify_claim_triage,
    extract_policy_identity,
)
from app.schemas import (
    ClaimTriageRequest,
    LLMClaimClassification,
    LLMCoverageAnalysis,
    PolicyIdentity,
    TriageDecision,
)

SAMPLE_POLICY_TEXT = """--- [עמוד 1] ---
פוליסת ביטוח רכב מקיף מס' CF-IL-2025-88412.
כיסוי לנזקי תאונה, התנגשות וצד ג'. השתתפות עצמית בסיסית 1,500 ש"ח.

--- [עמוד 2] ---
הרחבת נהג צעיר מתחת לגיל 24 בתוקף בכפוף לתוספת השתתפות עצמית.
חריג כללי: נהיגה תחת השפעת אלכוהול או סמים אינה מכוסה.
"""


def test_offline_mode_returns_none_client(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert _get_client() is None

    monkeypatch.setenv("GEMINI_API_KEY", "your_gemini_api_key_here")
    assert _get_client() is None


def test_offline_extract_policy_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    identity = asyncio.run(extract_policy_identity(SAMPLE_POLICY_TEXT))
    assert isinstance(identity, PolicyIdentity)
    assert identity.policy_number
    assert identity.base_deductible_ils >= 0


def test_offline_answer_coverage_question_has_page_citations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    analysis = asyncio.run(
        answer_coverage_question(
            SAMPLE_POLICY_TEXT,
            "נהג בן 22 פגע ברכב חונה, האם יש כיסוי?",
        )
    )
    assert isinstance(analysis, LLMCoverageAnalysis)
    assert len(analysis.cited_clauses) > 0
    assert any("[עמוד " in clause for clause in analysis.cited_clauses)


def test_offline_classify_claim_triage_detects_missing_docs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    claim = ClaimTriageRequest(
        policy_id=1,
        incident_date=date(2025, 6, 15),
        incident_description="תאונת פח בחניון מול רכב חונה",
        driver_age=22,
        estimated_damage_ils=8500.0,
        attached_documents=["צילום רישיון נהיגה"],
    )
    result = asyncio.run(classify_claim_triage(SAMPLE_POLICY_TEXT, claim))
    assert isinstance(result, LLMClaimClassification)
    assert result.recommended_decision == TriageDecision.MISSING_DOCUMENTS
    assert "דוח שמאי" in result.missing_documents
    assert any("[עמוד " in sec for sec in result.cited_policy_sections)

