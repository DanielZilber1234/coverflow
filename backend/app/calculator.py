from datetime import date
from typing import Optional

from app.schemas import DeterministicFinancialBreakdown, PolicyIdentity, PolicyType


def evaluate_deterministic_rules(
    policy: PolicyIdentity,
    incident_date: Optional[date] = None,
    driver_age: Optional[int] = None,
    estimated_damage_ils: Optional[float] = None,
) -> DeterministicFinancialBreakdown:
    """Evaluate deterministic policy validity, waiting periods, driver rules, and ILS payout."""
    check_date = incident_date or date.today()
    notes: list[str] = []
    missing_warnings: list[str] = []

    if policy.policy_type == PolicyType.CAR and driver_age is None:
        missing_warnings.append(
            "לא צוין גיל נהג — החישוב מניח נהג מעל גיל 24 (ללא תוספת השתתפות עצמית לנהג צעיר)."
        )
    if incident_date is None:
        missing_warnings.append("לא צוין תאריך אירוע — הבדיקה בוצעה לפי התאריך הנוכחי.")
    if estimated_damage_ils is None:
        missing_warnings.append(
            "לא הוזן סכום נזק משוער — מוצגת השתתפות עצמית בלבד ללא חישוב שיפוי נטו."
        )

    if check_date < policy.start_date or check_date > policy.expiration_date:
        reason = (
            f"הפוליסה אינה בתוקף בתאריך האירוע ({check_date.isoformat()}). "
            f"תקופת הביטוח: {policy.start_date.isoformat()} עד {policy.expiration_date.isoformat()}."
        )
        notes.append(reason)
        return DeterministicFinancialBreakdown(
            is_policy_active_on_date=False,
            hard_stop_reason=reason,
            calculated_deductible_ils=0.0,
            estimated_insurer_payout_ils=0.0,
            calculation_notes=notes,
            calculation_steps=notes,
            missing_context_warnings=missing_warnings,
        )

    notes.append(
        f"הפוליסה בתוקף בתאריך {check_date.isoformat()} "
        f"(טווח כיסוי: {policy.start_date.isoformat()}–{policy.expiration_date.isoformat()})."
    )

    if policy.policy_type == PolicyType.HEALTH and policy.waiting_period_days > 0:
        elapsed_days = (check_date - policy.start_date).days
        if elapsed_days < policy.waiting_period_days:
            reason = (
                f"תקופת אכשרה טרם הסתיימה: נדרשים {policy.waiting_period_days} ימי אכשרה, "
                f"וחלפו {elapsed_days} ימים בלבד מתחילת הפוליסה."
            )
            notes.append(reason)
            return DeterministicFinancialBreakdown(
                is_policy_active_on_date=True,
                hard_stop_reason=reason,
                calculated_deductible_ils=0.0,
                estimated_insurer_payout_ils=0.0,
                calculation_notes=notes,
                calculation_steps=notes,
                missing_context_warnings=missing_warnings,
            )
        notes.append(
            f"תקופת אכשרה הושלמה ({elapsed_days} ימים >= {policy.waiting_period_days} ימים)."
        )

    if (
        policy.policy_type == PolicyType.APARTMENT
        and policy.water_damage_deductible_ils is not None
    ):
        deductible = policy.water_damage_deductible_ils
        notes.append(
            f"השתתפות עצמית ייעודית לנזקי צנרת בדירה: {deductible:,.2f} ₪."
        )
    else:
        deductible = policy.base_deductible_ils
        notes.append(f"השתתפות עצמית בסיסית: {policy.base_deductible_ils:,.2f} ₪.")

    if driver_age is not None and driver_age < 24:
        if not policy.young_driver_covered:
            reason = "חריג נהג צעיר: גיל הנהג מתחת ל-24 והפוליסה אינה כוללת הרחבת נהג צעיר."
            notes.append(reason)
            return DeterministicFinancialBreakdown(
                is_policy_active_on_date=True,
                hard_stop_reason=reason,
                calculated_deductible_ils=0.0,
                estimated_insurer_payout_ils=0.0,
                calculation_notes=notes,
                calculation_steps=notes,
                missing_context_warnings=missing_warnings,
            )
        deductible += policy.young_driver_extra_deductible_ils
        notes.append(
            f"הרחבת נהג צעיר (גיל {driver_age} < 24): נוספה השתתפות עצמית של "
            f"{policy.young_driver_extra_deductible_ils:,.2f} ₪ "
            f"(סה\"כ השתתפות עצמית: {deductible:,.2f} ₪)."
        )

    if estimated_damage_ils is None:
        notes.append("לא הוזנה הערכת נזק בשקלים, ולכן חושבה ההשתתפות העצמית בלבד.")
        return DeterministicFinancialBreakdown(
            is_policy_active_on_date=True,
            hard_stop_reason=None,
            calculated_deductible_ils=deductible,
            estimated_insurer_payout_ils=0.0,
            calculation_notes=notes,
            calculation_steps=notes,
            missing_context_warnings=missing_warnings,
        )

    effective_deductible = min(deductible, estimated_damage_ils)
    raw_payout = max(0.0, estimated_damage_ils - effective_deductible)
    capped_payout = min(raw_payout, policy.max_coverage_limit_ils)

    notes.append(f"נזק מוערך: {estimated_damage_ils:,.2f} ₪.")
    if effective_deductible < deductible:
        notes.append(
            f"הנזק נמוך מההשתתפות העצמית, ולכן ההשתתפות העצמית בפועל הוגבלה לגובה הנזק "
            f"({effective_deductible:,.2f} ₪)."
        )
    notes.append(f"תשלום חישובי לפני תקרה: {raw_payout:,.2f} ₪.")
    if capped_payout < raw_payout:
        notes.append(
            f"הופעלה תקרת כיסוי מקסימלית של {policy.max_coverage_limit_ils:,.2f} ₪."
        )
    notes.append(f"תשלום משוער מחברת הביטוח: {capped_payout:,.2f} ₪.")

    return DeterministicFinancialBreakdown(
        is_policy_active_on_date=True,
        hard_stop_reason=None,
        calculated_deductible_ils=effective_deductible,
        estimated_insurer_payout_ils=capped_payout,
        calculation_notes=notes,
        calculation_steps=notes,
        missing_context_warnings=missing_warnings,
    )
