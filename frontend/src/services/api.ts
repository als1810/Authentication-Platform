export type RiskLevel = "low" | "medium" | "high";

export type RiskEvaluation = {
  score: number;
  level: RiskLevel;
  required_assurance: string[];
  factors: Array<{ code: string; label: string; points: number; explanation: string }>;
};

export type ApprovalRequest = {
  id: string;
  policy: {
    id: string;
    name: string;
    approver_ids: string[];
    required_approvals: number;
  };
  requester_id: string;
  action_type: string;
  action_payload: Record<string, unknown>;
  action_hash: string;
  created_at: string;
  expires_at: string;
  status: string;
  approval_count: number;
  responses: Array<{
    approver_id: string;
    decision: string;
    responded_at: string;
    comment: string | null;
  }>;
};

const API_BASE_URL = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000";

async function requestJson<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, options);
  if (!response.ok) {
    const message = await response.text();
    throw new Error(message || "Request failed");
  }
  return response.json() as Promise<T>;
}

export async function evaluateRisk(context: Record<string, boolean | number>): Promise<RiskEvaluation> {
  return requestJson<RiskEvaluation>("/api/v1/risk/evaluate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(context),
  });
}

export async function createApprovalPolicy(payload: Record<string, unknown>): Promise<unknown> {
  return requestJson<unknown>("/api/v1/approvals/policies", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function createApprovalRequest(payload: Record<string, unknown>): Promise<ApprovalRequest> {
  return requestJson<ApprovalRequest>("/api/v1/approvals/requests", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function respondToApproval(requestId: string, payload: Record<string, unknown>): Promise<ApprovalRequest> {
  return requestJson<ApprovalRequest>(`/api/v1/approvals/requests/${requestId}/responses`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function listPendingApprovals(approverId: string): Promise<ApprovalRequest[]> {
  return requestJson<ApprovalRequest[]>(`/api/v1/approvals/pending/${encodeURIComponent(approverId)}`);
}
