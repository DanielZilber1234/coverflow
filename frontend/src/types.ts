export type PolicyType = "car" | "apartment" | "health" | "other";

export type TriageDecision =
  | "approved_for_processing"
  | "missing_documents"
  | "rejected_hard_stop"
  | "manual_underwriter_review";

export interface PolicyIdentity {
  policy_number: string;
  insurer_name: string;
  policy_type: PolicyType;
  insured_name: string;
  start_date: string;
  expiration_date: string;
  base_deductible_ils: number;
  young_driver_covered: boolean;
  young_driver_extra_deductible_ils: number;
  max_coverage_limit_ils: number;
  waiting_period_days?: number;
  water_damage_deductible_ils?: number | null;
  key_coverages: string[];
  key_exclusions: string[];
}

export interface PolicyRecord extends PolicyIdentity {
  id: number;
  filename: string;
  page_count: number;
}

export interface PolicyPreviewResponse {
  filename: string;
  page_count: number;
  raw_text: string;
  extracted_identity: PolicyIdentity;
}

export interface CoverageQuestionRequest {
  question: string;
  driver_age?: number | null;
  estimated_damage_ils?: number | null;
  incident_date?: string | null;
}

export interface CitationVerification {
  clause: string;
  page_found: boolean;
  text_verified: boolean;
}

export interface LLMCoverageAnalysis {
  reasoning_steps?: string;
  is_covered_by_text: boolean;
  plain_hebrew_explanation: string;
  cited_clauses: string[];
  conditions_or_caveats: string[];
  confidence_score: number;
  verified_citations?: CitationVerification[];
}

export interface DeterministicFinancialBreakdown {
  is_policy_active_on_date: boolean;
  hard_stop_reason?: string | null;
  calculated_deductible_ils: number;
  estimated_insurer_payout_ils: number;
  calculation_notes: string[];
  calculation_steps?: string[];
  missing_context_warnings?: string[];
}

export interface CoverageAnswer {
  policy_id: number;
  analysis: LLMCoverageAnalysis;
  financials: DeterministicFinancialBreakdown;
  latency_ms: number;
}

export interface ClaimTriageRequest {
  policy_id: number;
  incident_date: string;
  incident_description: string;
  driver_age?: number | null;
  estimated_damage_ils: number;
  attached_documents: string[];
}

export interface LLMClaimClassification {
  claim_category: string;
  recommended_decision: TriageDecision;
  missing_documents: string[];
  ops_internal_summary: string;
  customer_draft_reply: string;
  cited_policy_sections: string[];
  confidence_score: number;
}

export interface ClaimTriageResult {
  policy_id: number;
  final_decision: TriageDecision;
  classification: LLMClaimClassification;
  financials: DeterministicFinancialBreakdown;
  latency_ms: number;
}

export interface AuditLogEntry {
  id: number;
  endpoint: string;
  policy_id: number | null;
  latency_ms: number;
  confidence_score: number | null;
  decision_summary: string | null;
  input_tokens: number;
  output_tokens: number;
  estimated_cost_usd: number;
  is_offline_fallback: boolean;
  created_at: string;
}

export interface AuditSummaryResponse {
  total_requests: number;
  total_input_tokens: number;
  total_output_tokens: number;
  total_cost_usd: number;
  avg_latency_ms: number;
  estimated_hours_saved: number;
}

export interface PolicyOverlapItem {
  area: string;
  overlapping_policy_numbers: string[];
  explanation: string;
  estimated_annual_savings_ils: number;
}

export interface CoverageGapItem {
  area: string;
  severity: string;
  explanation: string;
  recommendation: string;
}

export interface CrossPolicyAnalysisResult {
  analyzed_policies: PolicyRecord[];
  overlaps: PolicyOverlapItem[];
  coverage_gaps: CoverageGapItem[];
  executive_summary_hebrew: string;
  total_estimated_annual_savings_ils: number;
  confidence_score: number;
  latency_ms: number;
}

