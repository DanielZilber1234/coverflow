from datetime import date
import io
from pathlib import Path

from fastapi.testclient import TestClient
from pypdf import PdfWriter
import pytest

from app.calculator import evaluate_deterministic_rules
from app.main import app
from app.schemas import PolicyIdentity, PolicyType


def test_health_waiting_period_hard_stop_and_pass() -> None:
    health_policy = PolicyIdentity(
        policy_number="HLT-2025-01",
        insurer_name="מגן בריאות",
        policy_type=PolicyType.HEALTH,
        insured_name="נועה לוי",
        start_date=date(2025, 1, 1),
        expiration_date=date(2025, 12, 31),
        base_deductible_ils=500.0,
        young_driver_covered=True,
        young_driver_extra_deductible_ils=0.0,
        max_coverage_limit_ils=100000.0,
        waiting_period_days=90,
        key_coverages=["ניתוחים פרטיים"],
        key_exclusions=["מצב רפואי קודם"],
    )

    blocked = evaluate_deterministic_rules(
        health_policy,
        incident_date=date(2025, 1, 31),
        estimated_damage_ils=10000.0,
    )
    assert blocked.is_policy_active_on_date is True
    assert blocked.hard_stop_reason is not None
    assert "תקופת אכשרה" in blocked.hard_stop_reason
    assert blocked.estimated_insurer_payout_ils == 0.0

    allowed = evaluate_deterministic_rules(
        health_policy,
        incident_date=date(2025, 5, 1),
        estimated_damage_ils=10000.0,
    )
    assert allowed.hard_stop_reason is None
    assert allowed.calculated_deductible_ils == 500.0
    assert allowed.estimated_insurer_payout_ils == 9500.0


def test_apartment_water_damage_deductible() -> None:
    apt_policy = PolicyIdentity(
        policy_number="APT-2025-77",
        insurer_name="מגן דירה",
        policy_type=PolicyType.APARTMENT,
        insured_name="אורי כהן",
        start_date=date(2025, 1, 1),
        expiration_date=date(2025, 12, 31),
        base_deductible_ils=1500.0,
        young_driver_covered=True,
        young_driver_extra_deductible_ils=0.0,
        max_coverage_limit_ils=250000.0,
        water_damage_deductible_ils=900.0,
        key_coverages=["נזקי צנרת ומים"],
        key_exclusions=["בלאי טבעי"],
    )

    result = evaluate_deterministic_rules(
        apt_policy,
        incident_date=date(2025, 6, 1),
        estimated_damage_ils=5000.0,
    )
    assert result.hard_stop_reason is None
    assert result.calculated_deductible_ils == 900.0
    assert result.estimated_insurer_payout_ils == 4100.0
    assert any("צנרת" in note for note in result.calculation_notes)


def test_upload_scanned_image_and_blank_pdf_vision_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "vision_coverflow.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with TestClient(app) as client:
        png_resp = client.post(
            "/api/policies/upload",
            files={"file": ("scan.png", b"\x89PNG\r\n\x1a\nfake-image", "image/png")},
        )
        assert png_resp.status_code == 200
        assert png_resp.json()["filename"] == "scan.png"
        assert png_resp.json()["page_count"] == 1

        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        buf = io.BytesIO()
        writer.write(buf)
        scanned_pdf_resp = client.post(
            "/api/policies/upload",
            files={"file": ("scanned_policy.pdf", buf.getvalue(), "application/pdf")},
        )
        assert scanned_pdf_resp.status_code == 200
        assert scanned_pdf_resp.json()["filename"] == "scanned_policy.pdf"

