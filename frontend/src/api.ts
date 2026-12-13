import type {
  AuditLogEntry,
  AuditSummaryResponse,
  ClaimTriageRequest,
  ClaimTriageResult,
  CoverageAnswer,
  CoverageQuestionRequest,
  CrossPolicyAnalysisResult,
  PolicyPreviewResponse,
  PolicyRecord,
} from "./types";

const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let message = `שגיאת שרת (${res.status})`;
    try {
      const body = await res.json();
      if (body && typeof body.detail === "string") {
        message = body.detail;
      }
    } catch {
      // keep default message
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export async function checkHealth(): Promise<{ status: string; service: string }> {
  const res = await fetch(`${API_BASE}/health`);
  return handleResponse(res);
}

export async function fetchPolicies(): Promise<PolicyRecord[]> {
  const res = await fetch(`${API_BASE}/api/policies`);
  return handleResponse(res);
}

export async function seedDemoPolicy(): Promise<PolicyRecord> {
  const res = await fetch(`${API_BASE}/api/policies/seed-demo`, {
    method: "POST",
  });
  return handleResponse(res);
}

export async function uploadPolicyPdf(file: File): Promise<PolicyRecord> {
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetch(`${API_BASE}/api/policies/upload`, {
    method: "POST",
    body: formData,
  });
  return handleResponse(res);
}

export async function extractPolicyPreview(
  file: File
): Promise<PolicyPreviewResponse> {
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetch(`${API_BASE}/api/policies/extract-preview`, {
    method: "POST",
    body: formData,
  });
  return handleResponse(res);
}

export async function confirmPolicy(
  payload: PolicyPreviewResponse
): Promise<PolicyRecord> {
  const res = await fetch(`${API_BASE}/api/policies/confirm`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleResponse(res);
}

export async function askCoverageQuestion(
  policyId: number,
  payload: CoverageQuestionRequest
): Promise<CoverageAnswer> {
  const res = await fetch(`${API_BASE}/api/policies/${policyId}/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleResponse(res);
}

export async function triageClaim(
  payload: ClaimTriageRequest
): Promise<ClaimTriageResult> {
  const res = await fetch(`${API_BASE}/api/claims/triage`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleResponse(res);
}

export async function seedSecondDemoPolicy(): Promise<PolicyRecord> {
  const res = await fetch(`${API_BASE}/api/policies/seed-second-demo`, {
    method: "POST",
  });
  return handleResponse(res);
}

export async function crossAnalyzePolicies(
  policyIds: number[]
): Promise<CrossPolicyAnalysisResult> {
  const res = await fetch(`${API_BASE}/api/policies/cross-analyze`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ policy_ids: policyIds }),
  });
  return handleResponse(res);
}

export async function fetchAuditLogs(): Promise<AuditLogEntry[]> {
  const res = await fetch(`${API_BASE}/api/audit-logs`);
  return handleResponse(res);
}

export async function fetchAuditSummary(): Promise<AuditSummaryResponse> {
  const res = await fetch(`${API_BASE}/api/audit-logs/summary`);
  return handleResponse(res);
}

