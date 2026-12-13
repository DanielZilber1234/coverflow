import asyncio

import pytest

from app.citation_verifier import verify_citations
from app.llm_service import answer_coverage_question
from app.rag_service import chunk_policy_pages, retrieve_relevant_chunks

MULTI_PAGE_POLICY = """--- [עמוד 1] ---
הגדרות כלליות ופרטי המבוטח. שם המבוטח דניאל זילבר, מספר פוליסה 88412.

--- [עמוד 2] ---
תשלום פרמיה חודשית ואמצעי תשלום בהוראת קבע בכרטיס אשראי.

--- [עמוד 3] ---
נוהל ביטול פוליסה והחזרי פרמיה יחסיים במקרה של מכירת הרכב.

--- [עמוד 4] ---
הרחבת כיסוי למערכת שמע מקורית ואביזרי בטיחות מותקנים מראש.

--- [עמוד 5] ---
כיסוי שבר שמשות ושירותי גרירה וחילוץ 24/7 ללא השתתפות עצמית במקרה של נזק לשמשה הקדמית.

--- [עמוד 6] ---
חריגים כלליים: נהיגה תחת השפעת אלכוהול או סמים אינה מכוסה בשום מקרה.
"""


def test_chunk_policy_pages_preserves_page_numbers() -> None:
    chunks = chunk_policy_pages(MULTI_PAGE_POLICY, chunk_size=120, overlap=30)
    assert len(chunks) >= 6
    page_nums = {c["page_num"] for c in chunks}
    assert page_nums == {1, 2, 3, 4, 5, 6}


def test_retrieve_relevant_chunks_finds_matching_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    top_chunks = retrieve_relevant_chunks(
        MULTI_PAGE_POLICY,
        query="האם יש כיסוי שבר שמשות ושירותי גרירה?",
        top_k=2,
    )
    assert len(top_chunks) == 2
    assert top_chunks[0]["page_num"] == 5
    assert top_chunks[0]["page_tag"] == "[עמוד 5]"


def test_verify_citations_valid_and_invalid_pages() -> None:
    citations = [
        "[עמוד 5] כיסוי שבר שמשות ושירותי גרירה וחילוץ",
        "[עמוד 99] סעיף שאינו קיים בפוליסה",
        "[עמוד 1] ביטוח יאכטה פרטית וטיסה לחלל",
    ]
    verified = verify_citations(MULTI_PAGE_POLICY, citations)

    assert len(verified) == 3
    assert verified[0]["page_found"] is True
    assert verified[0]["text_verified"] is True

    assert verified[1]["page_found"] is False
    assert verified[1]["text_verified"] is False

    assert verified[2]["page_found"] is True
    assert verified[2]["text_verified"] is False


def test_answer_coverage_question_populates_verified_citations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    analysis = asyncio.run(
        answer_coverage_question(
            MULTI_PAGE_POLICY,
            "האם נהיגה תחת השפעת אלכוהול מכוסה?",
        )
    )
    assert len(analysis.verified_citations) > 0
    assert all("page_found" in item and "text_verified" in item for item in analysis.verified_citations)
    assert any(item["page_found"] is True for item in analysis.verified_citations)

