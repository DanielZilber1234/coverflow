from datetime import date
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class PolicyType(str, Enum):
    CAR = "car"
    APARTMENT = "apartment"
    HEALTH = "health"
    OTHER = "other"


class TriageDecision(str, Enum):
    APPROVED_FOR_PROCESSING = "approved_for_processing"
    MISSING_DOCUMENTS = "missing_documents"
    REJECTED_HARD_STOP = "rejected_hard_stop"
    MANUAL_UNDERWRITER_REVIEW = "manual_underwriter_review"


class PolicyIdentity(BaseModel):
    policy_number: str = Field(description="מספר הפוליסה כפי שמופיע במסמך")
    insurer_name: str = Field(description="שם חברת הביטוח")
    policy_type: PolicyType
    insured_name: str = Field(description="שם המבוטח הראשי")
    start_date: date = Field(description="תאריך תחילת ביטוח בפורמט YYYY-MM-DD")
    expiration_date: date = Field(description="תאריך סיום ביטוח בפורמט YYYY-MM-DD")
    base_deductible_ils: float = Field(ge=0, description="השתתפות עצמית בסיסית בשקלים")
    young_driver_covered: bool = Field(description="האם הפוליסה כוללת כיסוי לנהג צעיר מתחת לגיל 24")
    young_driver_extra_deductible_ils: float = Field(
        default=0.0, ge=0, description="תוספת השתתפות עצמית לנהג צעיר בשקלים"
    )
    max_coverage_limit_ils: float = Field(ge=0, description="תקרת כיסוי מקסימלית בשקלים")
    waiting_period_days: int = Field(default=0, ge=0, description="תקופת אכשרה בימים לביטוח בריאות")
    water_damage_deductible_ils: Optional[float] = Field(
        default=None, ge=0, description="השתתפות עצמית ייעודית לנזקי צנרת בביטוח דירה"
    )
    key_coverages: list[str] = Field(description="רשימת כיסויים עיקריים בשפה פשוטה")
    key_exclusions: list[str] = Field(description="רשימת חריגים בולטים בפוליסה")


class PolicyRecord(PolicyIdentity):
    id: int
    filename: str
    page_count: int


class PolicyPreviewResponse(BaseModel):
    filename: str
    page_count: int
    raw_text: str
    extracted_identity: PolicyIdentity


PolicyPreviewRequest = PolicyPreviewResponse


class CoverageQuestionRequest(BaseModel):
    question: str = Field(min_length=3, description="שאלת המבוטח בשפה חופשית")
    driver_age: Optional[int] = Field(default=None, ge=16, le=120)
    estimated_damage_ils: Optional[float] = Field(default=None, ge=0)
    incident_date: Optional[date] = Field(default=None)


class LLMCoverageAnalysis(BaseModel):
    reasoning_steps: str = Field(
        default="", description="ניתוח צעד-אחר-צעד של הסעיפים והחריגים לפני ההכרעה"
    )
    is_covered_by_text: bool = Field(description="האם האירוע מכוסה לפי נוסח הפוליסה")
    plain_hebrew_explanation: str = Field(description="הסבר ברור ותמציתי בעברית למבוטח")
    cited_clauses: list[str] = Field(description="ציטוטים מדויקים ומספרי עמודים מהפוליסה")
    conditions_or_caveats: list[str] = Field(description="תנאים מקדימים או סייגים רלוונטיים")
    confidence_score: float = Field(ge=0.0, le=1.0)
    verified_citations: list[dict] = Field(default_factory=list)


class DeterministicFinancialBreakdown(BaseModel):
    is_policy_active_on_date: bool
    hard_stop_reason: Optional[str] = None
    calculated_deductible_ils: float
    estimated_insurer_payout_ils: float
    calculation_notes: list[str]
    calculation_steps: list[str] = Field(default_factory=list)
    missing_context_warnings: list[str] = Field(default_factory=list)


class CoverageAnswer(BaseModel):
    policy_id: int
    analysis: LLMCoverageAnalysis
    financials: DeterministicFinancialBreakdown
    latency_ms: int


class ClaimTriageRequest(BaseModel):
    policy_id: int
    incident_date: date
    incident_description: str = Field(min_length=5)
    driver_age: Optional[int] = Field(default=None, ge=16, le=120)
    estimated_damage_ils: float = Field(ge=0)
    attached_documents: list[str] = Field(default_factory=list)


class LLMClaimClassification(BaseModel):
    claim_category: str = Field(description="סוג התביעה, למשל: תאונת פח, שמשות, גניבה, נזק צנרת")
    recommended_decision: TriageDecision
    missing_documents: list[str] = Field(description="מסמכים שחסרים להמשך טיפול")
    ops_internal_summary: str = Field(description="תקציר מקצועי לנציג התפעול")
    customer_draft_reply: str = Field(description="טיוטת הודעה אמפתית וברורה ללקוח")
    cited_policy_sections: list[str]
    confidence_score: float = Field(ge=0.0, le=1.0)


class ClaimTriageResult(BaseModel):
    policy_id: int
    final_decision: TriageDecision
    classification: LLMClaimClassification
    financials: DeterministicFinancialBreakdown
    latency_ms: int


class CrossPolicyAnalysisRequest(BaseModel):
    policy_ids: list[int] = Field(min_length=2, description="מזהי הפוליסות להשוואה")


class PolicyOverlapItem(BaseModel):
    area: str = Field(description="תחום הכיסוי החופף, למשל: שמשות וגרירה, כיסוי אמבולטורי")
    overlapping_policy_numbers: list[str]
    explanation: str
    estimated_annual_savings_ils: float = Field(ge=0)


class CoverageGapItem(BaseModel):
    area: str = Field(description="תחום שבו חסר כיסוי בתיק הביטוחי")
    severity: str = Field(description="רמת חומרה: high, medium או low")
    explanation: str
    recommendation: str


class LLMCrossPolicyAnalysis(BaseModel):
    overlaps: list[PolicyOverlapItem]
    coverage_gaps: list[CoverageGapItem]
    executive_summary_hebrew: str
    confidence_score: float = Field(ge=0.0, le=1.0)


class CrossPolicyAnalysisResult(BaseModel):
    analyzed_policies: list[PolicyRecord]
    overlaps: list[PolicyOverlapItem]
    coverage_gaps: list[CoverageGapItem]
    executive_summary_hebrew: str
    total_estimated_annual_savings_ils: float
    confidence_score: float
    latency_ms: int


class AuditSummaryResponse(BaseModel):
    total_requests: int
    total_input_tokens: int
    total_output_tokens: int
    total_cost_usd: float
    avg_latency_ms: float
    estimated_hours_saved: float

