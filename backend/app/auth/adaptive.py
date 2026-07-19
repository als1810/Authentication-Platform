"""Adaptive login orchestration across auth, risk, approvals, and audit."""

from __future__ import annotations

from dataclasses import dataclass
from threading import Lock
from typing import Any

from app.approval import ApprovalEngine, ApprovalStatus, Decision
from app.audit import AuditLedger
from app.auth.service import AuthenticationService, TokenPair
from app.risk import LoginContext, RiskDecision, RiskEngine, RiskLevel
from dataclasses import asdict


@dataclass(frozen=True, slots=True)
class AdaptiveLoginResult:
    status: str
    risk: RiskDecision
    tokens: TokenPair | None = None
    approval_request_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"status": self.status, "risk": self.risk.to_dict()}
        if self.tokens:
            result["tokens"] = self.tokens.to_dict()
        if self.approval_request_id:
            result["approval_request_id"] = self.approval_request_id
        return result


class AdaptiveLoginService:
    """Prevents session issuance until the required risk assurance is complete."""

    def __init__(self, *, auth: AuthenticationService, risk: RiskEngine, approvals: ApprovalEngine, audit: AuditLedger) -> None:
        self._auth = auth
        self._risk = risk
        self._approvals = approvals
        self._audit = audit
        self._pending_users: dict[str, str] = {}
        self._pending_decisions: dict[str, RiskDecision] = {}
        self._lock = Lock()

    def start(
        self,
        *,
        email: str,
        password: str,
        totp_code: str,
        context: LoginContext,
        approval_policy_id: str | None = None,
    ) -> AdaptiveLoginResult:
        user = self._auth.verify_primary_authentication(email=email, password=password, totp_code=totp_code)
        self._audit.append(actor_id=user.id, event_type="login.requested", payload={"email": user.email})
        decision = self._risk.evaluate(context)
        # Include the evaluated login context in the audit event for visibility.
        self._audit.append(
            actor_id="system",
            event_type="risk.calculated",
            payload={
                "user_id": user.id,
                "score": decision.score,
                "level": decision.level.value,
                "factors": [item.code for item in decision.factors],
                "context": asdict(context),
            },
        )

        if decision.level is RiskLevel.LOW:
            tokens = self._auth.issue_session_for_user(user_id=user.id)
            self._audit.append(actor_id="system", event_type="session.created", payload={"user_id": user.id, "risk_score": decision.score})
            return AdaptiveLoginResult("authenticated", decision, tokens=tokens)

        if decision.level is RiskLevel.MEDIUM:
            self._audit.append(actor_id="system", event_type="device.verification_required", payload={"user_id": user.id, "risk_score": decision.score})
            return AdaptiveLoginResult("device_verification_required", decision)

        if not approval_policy_id:
            raise ValueError("approval_policy_id is required for high-risk login")
        with self._lock:
            request = self._approvals.create_request(
                policy_id=approval_policy_id,
                requester_id=user.id,
                action_type="login.session",
                action_payload={"user_id": user.id, "email": user.email, "risk_score": decision.score, "risk_level": decision.level.value},
            )
            self._pending_users[request.id] = user.id
            self._pending_decisions[request.id] = decision
        self._audit.append(actor_id=user.id, event_type="approval.requested", payload={"approval_request_id": request.id, "risk_score": decision.score})
        return AdaptiveLoginResult("approval_pending", decision, approval_request_id=request.id)

    def respond_to_approval(self, *, request_id: str, approver_id: str, decision: Decision, comment: str | None = None) -> AdaptiveLoginResult | None:
        request = self._approvals.respond(request_id=request_id, approver_id=approver_id, decision=decision, comment=comment)
        self._audit.append(
            actor_id=approver_id,
            event_type=f"approval.{decision.value}d",
            payload={"approval_request_id": request.id, "status": request.status.value},
        )
        if request.status is not ApprovalStatus.APPROVED:
            if request.status is not ApprovalStatus.PENDING:
                with self._lock:
                    self._pending_users.pop(request.id, None)
                    self._pending_decisions.pop(request.id, None)
            return None
        with self._lock:
            user_id = self._pending_users.pop(request.id, None)
            risk_decision = self._pending_decisions.pop(request.id, None)
        if user_id is None or risk_decision is None:
            raise ValueError("approved request is not associated with an adaptive login")
        tokens = self._auth.issue_session_for_user(user_id=user_id)
        self._audit.append(actor_id="system", event_type="session.created", payload={"user_id": user_id, "approval_request_id": request.id})
        return AdaptiveLoginResult("authenticated", risk_decision, tokens=tokens, approval_request_id=request.id)
