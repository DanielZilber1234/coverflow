from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.llm_service import calculate_gemini_cost_usd
from app.main import app


def test_calculate_gemini_cost_usd_deterministic() -> None:
    assert calculate_gemini_cost_usd(1_000_000, 1_000_000, True) == 0.0
    assert calculate_gemini_cost_usd(1_000_000, 0, False) == 0.15
    assert calculate_gemini_cost_usd(0, 1_000_000, False) == 0.60
    assert calculate_gemini_cost_usd(2000, 500, False) == 0.0006


def test_finops_audit_logs_and_summary_e2e(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "finops_coverflow.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with TestClient(app) as client:
        policies = client.get("/api/policies").json()
        policy = policies[0]

        ask_resp = client.post(
            f"/api/policies/{policy['id']}/ask",
            json={
                "question": "האם יש כיסוי לשמשות?",
                "driver_age": 30,
                "estimated_damage_ils": 3000.0,
                "incident_date": policy["start_date"],
            },
        )
        assert ask_resp.status_code == 200

        logs = client.get("/api/audit-logs").json()
        assert len(logs) == 1
        assert logs[0]["input_tokens"] > 0
        assert logs[0]["output_tokens"] > 0
        assert logs[0]["estimated_cost_usd"] == 0.0
        assert logs[0]["is_offline_fallback"] is True

        summary = client.get("/api/audit-logs/summary").json()
        assert summary["total_requests"] == 1
        assert summary["total_input_tokens"] == logs[0]["input_tokens"]
        assert summary["total_output_tokens"] == logs[0]["output_tokens"]
        assert summary["total_cost_usd"] == 0.0
        assert summary["estimated_hours_saved"] == 0.2

