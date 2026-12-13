from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.main import app


def test_cross_analyze_rejects_invalid_requests(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "cross_invalid.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with TestClient(app) as client:
        single_resp = client.post(
            "/api/policies/cross-analyze",
            json={"policy_ids": [1]},
        )
        assert single_resp.status_code == 422

        dup_resp = client.post(
            "/api/policies/cross-analyze",
            json={"policy_ids": [1, 1]},
        )
        assert dup_resp.status_code == 400

        missing_resp = client.post(
            "/api/policies/cross-analyze",
            json={"policy_ids": [1, 9999]},
        )
        assert missing_resp.status_code == 404

        dup_demo_id = client.post("/api/policies/seed-demo").json()["id"]
        same_num_resp = client.post(
            "/api/policies/cross-analyze",
            json={"policy_ids": [1, dup_demo_id]},
        )
        assert same_num_resp.status_code == 400


def test_cross_analyze_two_policies_end_to_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "cross_e2e.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with TestClient(app) as client:
        first_policies = client.get("/api/policies").json()
        first_id = first_policies[0]["id"]

        second_resp = client.post("/api/policies/seed-second-demo")
        assert second_resp.status_code == 200
        second_id = second_resp.json()["id"]

        analyze_resp = client.post(
            "/api/policies/cross-analyze",
            json={"policy_ids": [first_id, second_id]},
        )
        assert analyze_resp.status_code == 200
        body = analyze_resp.json()

        assert len(body["analyzed_policies"]) == 2
        assert len(body["overlaps"]) > 0
        assert len(body["coverage_gaps"]) > 0
        expected_total = round(
            sum(item["estimated_annual_savings_ils"] for item in body["overlaps"]),
            2,
        )
        assert body["total_estimated_annual_savings_ils"] == expected_total

        logs = client.get("/api/audit-logs").json()
        assert any(log["endpoint"] == "/api/policies/cross-analyze" for log in logs)

