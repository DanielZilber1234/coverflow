from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.main import app


def test_hitl_extract_preview_edit_and_confirm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "hitl_coverflow.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with TestClient(app) as client:
        preview_resp = client.post(
            "/api/policies/extract-preview",
            files={"file": ("scan.png", b"\x89PNG\r\n\x1a\nfake-image", "image/png")},
        )
        assert preview_resp.status_code == 200
        preview = preview_resp.json()
        assert preview["filename"] == "scan.png"

        # Verify preview was NOT persisted yet (only seeded demo policy exists)
        policies_before = client.get("/api/policies").json()
        assert all(p["filename"] != "scan.png" for p in policies_before)

        # User edits base_deductible_ils and sets valid dates before confirming
        current_year = date.today().year
        preview["extracted_identity"]["base_deductible_ils"] = 2500.0
        preview["extracted_identity"]["start_date"] = f"{current_year}-01-01"
        preview["extracted_identity"]["expiration_date"] = f"{current_year}-12-31"

        confirm_resp = client.post("/api/policies/confirm", json=preview)
        assert confirm_resp.status_code == 200
        confirmed = confirm_resp.json()
        assert confirmed["base_deductible_ils"] == 2500.0

        # Verify /ask uses the user-confirmed deductible
        ask_resp = client.post(
            f"/api/policies/{confirmed['id']}/ask",
            json={
                "question": "מה גובה השיפוי לתאונת פח?",
                "driver_age": 30,
                "estimated_damage_ils": 10000.0,
                "incident_date": f"{current_year}-06-15",
            },
        )
        assert ask_resp.status_code == 200
        financials = ask_resp.json()["financials"]
        assert financials["calculated_deductible_ils"] == 2500.0
        assert financials["estimated_insurer_payout_ils"] == 7500.0


def test_missing_context_warnings_on_incomplete_car_question(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "warnings_coverflow.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with TestClient(app) as client:
        policies = client.get("/api/policies").json()
        car_policy = policies[0]

        ask_resp = client.post(
            f"/api/policies/{car_policy['id']}/ask",
            json={"question": "האם יש כיסוי לתאונה?"},
        )
        assert ask_resp.status_code == 200
        warnings = ask_resp.json()["financials"]["missing_context_warnings"]
        assert len(warnings) == 3
        assert any("גיל נהג" in w for w in warnings)
        assert any("תאריך אירוע" in w for w in warnings)
        assert any("סכום נזק" in w for w in warnings)

