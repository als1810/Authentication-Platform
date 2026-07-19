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

export type AuthTokens = {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
};

export type AuditEvent = {
  id: string;
  sequence: number;
  occurred_at: string;
  actor_id: string;
  event_type: string;
  payload: Record<string, unknown>;
  previous_hash: string;
  event_hash: string;
};

export type AdaptiveLoginResult = {
  status: string;
  risk: RiskEvaluation;
  tokens?: AuthTokens;
  approval_request_id?: string;
};

export type DemoCredentials = {
  email: string;
  password: string;
  totp_secret: string;
  current_totp_code: string;
  provisioning_uri: string | null;
};

export type RegisterResult = {
  id: string;
  email: string;
};

export type TotpEnrollmentResult = {
  secret: string;
  provisioning_uri: string;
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

export async function register(email: string, password: string): Promise<RegisterResult> {
  return requestJson<RegisterResult>("/api/v1/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
}

export async function beginTotpEnrollment(userId: string): Promise<TotpEnrollmentResult> {
  return requestJson<TotpEnrollmentResult>("/api/v1/auth/totp/enroll", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_id: userId }),
  });
}

async function requestNoContent(path: string, options?: RequestInit): Promise<void> {
  const response = await fetch(`${API_BASE_URL}${path}`, options);
  if (!response.ok) {
    const message = await response.text();
    throw new Error(message || "Request failed");
  }
}

export async function confirmTotpEnrollment(userId: string, code: string): Promise<void> {
  return requestNoContent("/api/v1/auth/totp/confirm", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_id: userId, code }),
  });
}

export async function login(email: string, password: string, totp_code: string): Promise<AuthTokens> {
  return requestJson<AuthTokens>("/api/v1/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password, totp_code }),
  });
}

export async function getDemoCredentials(): Promise<DemoCredentials> {
  return requestJson<DemoCredentials>("/api/v1/auth/demo");
}

export async function adaptiveLogin(payload: {
  email: string;
  password: string;
  totp_code: string;
  context: Record<string, boolean | number>;
  approval_policy_id?: string;
}): Promise<AdaptiveLoginResult> {
  return requestJson<AdaptiveLoginResult>("/api/v1/adaptive-login/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function fetchAuditEvents(): Promise<AuditEvent[]> {
  return requestJson<AuditEvent[]>("/api/v1/audit/events");
}

export async function verifyAuditLedger(): Promise<{ valid: boolean; checked_events: number; broken_sequence: number | null; reason: string | null }> {
  return requestJson<{ valid: boolean; checked_events: number; broken_sequence: number | null; reason: string | null }>("/api/v1/audit/verify");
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
