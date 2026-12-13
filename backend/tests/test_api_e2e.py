from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.main import app


@pytest.fixture()
def api_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "e2e_coverflow.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with TestClient(app) as client:
        yield client


def test_health_and_seed_demo_policy(api_client: TestClient) -> None:
    health_resp = api_client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json() == {"status": "ok", "service": "coverflow-backend"}

    seed_resp = api_client.post("/api/policies/seed-demo")
    assert seed_resp.status_code == 200
    seeded = seed_resp.json()
    assert seeded["policy_number"]

    list_resp = api_client.get("/api/policies")
    assert list_resp.status_code == 200
    policies = list_resp.json()
    assert len(policies) >= 1
    assert policies[0]["id"] == seeded["id"]


def test_upload_validation_errors(api_client: TestClient) -> None:
    non_pdf_resp = api_client.post(
        "/api/policies/upload",
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert non_pdf_resp.status_code == 400

    corrupt_pdf_resp = api_client.post(
        "/api/policies/upload",
        files={"file": ("broken.pdf", b"not-a-real-pdf", "application/pdf")},
    )
    assert corrupt_pdf_resp.status_code == 422


def test_ask_coverage_with_young_driver(api_client: TestClient) -> None:
    policies = api_client.get("/api/policies").json()
    policy = policies[0]

    ask_resp = api_client.post(
        f"/api/policies/{policy['id']}/ask",
        json={
            "question": "נהג בן 22 פגע ברכב חונה, מה הכיסוי וכמה אשלם?",
            "driver_age": 22,
            "estimated_damage_ils": 10000.0,
            "incident_date": policy["start_date"],
        },
    )
    assert ask_resp.status_code == 200
    body = ask_resp.json()
    assert body["analysis"]["plain_hebrew_explanation"]
    assert any("[עמוד " in c for c in body["analysis"]["cited_clauses"])
    assert body["financials"]["is_policy_active_on_date"] is True
    assert body["financials"]["calculated_deductible_ils"] == 2250.0
    assert body["financials"]["estimated_insurer_payout_ils"] == 7750.0


def test_triage_expired_policy_hard_stop_override_and_audit_logs(
    api_client: TestClient,
) -> None:
    policies = api_client.get("/api/policies").json()
    policy = policies[0]
    expired_date = date.fromisoformat(policy["expiration_date"]) + timedelta(days=15)

    triage_resp = api_client.post(
        "/api/claims/triage",
        json={
            "policy_id": policy["id"],
            "incident_date": expired_date.isoformat(),
            "incident_description": "תאונת פח בחניון מול רכב חונה",
            "driver_age": 30,
            "estimated_damage_ils": 12000.0,
            "attached_documents": ["דוח שמאי", "צילום רישיון נהיגה", "תמונות מזירת האירוע"],
        },
    )
    assert triage_resp.status_code == 200
    triage_body = triage_resp.json()
    assert triage_body["final_decision"] == "rejected_hard_stop"
    assert triage_body["financials"]["is_policy_active_on_date"] is False
    assert triage_body["financials"]["estimated_insurer_payout_ils"] == 0.0

    logs_resp = api_client.get("/api/audit-logs")
    assert logs_resp.status_code == 200
    logs = logs_resp.json()
    assert len(logs) >= 1
    assert any(log["endpoint"] == "/api/claims/triage" for log in logs)

