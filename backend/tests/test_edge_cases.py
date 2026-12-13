from datetime import date

from app.calculator import evaluate_deterministic_rules
from app.schemas import PolicyIdentity, PolicyType


def _sample_policy(
    *,
    young_driver_covered: bool = True,
    base_deductible_ils: float = 1500.0,
    young_driver_extra_deductible_ils: float = 750.0,
    max_coverage_limit_ils: float = 120000.0,
) -> PolicyIdentity:
    return PolicyIdentity(
        policy_number="CF-2025-1001",
        insurer_name="הראל חברה לביטוח",
        policy_type=PolicyType.CAR,
        insured_name="דניאל כהן",
        start_date=date(2025, 1, 1),
        expiration_date=date(2025, 12, 31),
        base_deductible_ils=base_deductible_ils,
        young_driver_covered=young_driver_covered,
        young_driver_extra_deductible_ils=young_driver_extra_deductible_ils,
        max_coverage_limit_ils=max_coverage_limit_ils,
        key_coverages=["ביטוח מקיף", "צד ג'"],
        key_exclusions=["נהיגה בשכרות"],
    )


def test_expired_policy_hard_stop() -> None:
    policy = _sample_policy()
    result = evaluate_deterministic_rules(
        policy,
        incident_date=date(2026, 1, 15),
        driver_age=30,
        estimated_damage_ils=10000.0,
    )
    assert result.is_policy_active_on_date is False
    assert result.hard_stop_reason is not None
    assert result.calculated_deductible_ils == 0.0
    assert result.estimated_insurer_payout_ils == 0.0


def test_pre_start_policy_hard_stop() -> None:
    policy = _sample_policy()
    result = evaluate_deterministic_rules(
        policy,
        incident_date=date(2024, 12, 20),
        driver_age=30,
        estimated_damage_ils=10000.0,
    )
    assert result.is_policy_active_on_date is False
    assert result.hard_stop_reason is not None
    assert result.calculated_deductible_ils == 0.0
    assert result.estimated_insurer_payout_ils == 0.0


def test_young_driver_excluded_hard_stop() -> None:
    policy = _sample_policy(young_driver_covered=False)
    result = evaluate_deterministic_rules(
        policy,
        incident_date=date(2025, 6, 1),
        driver_age=21,
        estimated_damage_ils=10000.0,
    )
    assert result.is_policy_active_on_date is True
    assert result.hard_stop_reason is not None
    assert "נהג צעיר" in result.hard_stop_reason
    assert result.calculated_deductible_ils == 0.0
    assert result.estimated_insurer_payout_ils == 0.0


def test_young_driver_covered_extra_deductible() -> None:
    policy = _sample_policy(
        young_driver_covered=True,
        base_deductible_ils=1500.0,
        young_driver_extra_deductible_ils=750.0,
    )
    result = evaluate_deterministic_rules(
        policy,
        incident_date=date(2025, 6, 1),
        driver_age=22,
        estimated_damage_ils=10000.0,
    )
    assert result.is_policy_active_on_date is True
    assert result.hard_stop_reason is None
    assert result.calculated_deductible_ils == 2250.0
    assert result.estimated_insurer_payout_ils == 7750.0


def test_damage_below_deductible() -> None:
    policy = _sample_policy(base_deductible_ils=1500.0)
    result = evaluate_deterministic_rules(
        policy,
        incident_date=date(2025, 6, 1),
        driver_age=35,
        estimated_damage_ils=800.0,
    )
    assert result.is_policy_active_on_date is True
    assert result.hard_stop_reason is None
    assert result.calculated_deductible_ils == 800.0
    assert result.estimated_insurer_payout_ils == 0.0


def test_payout_capped_at_max_limit() -> None:
    policy = _sample_policy(
        base_deductible_ils=1500.0,
        max_coverage_limit_ils=50000.0,
    )
    result = evaluate_deterministic_rules(
        policy,
        incident_date=date(2025, 6, 1),
        driver_age=35,
        estimated_damage_ils=80000.0,
    )
    assert result.is_policy_active_on_date is True
    assert result.hard_stop_reason is None
    assert result.calculated_deductible_ils == 1500.0
    assert result.estimated_insurer_payout_ils == 50000.0

