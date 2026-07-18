"""Policy-driven approvals for high-risk logins and sensitive actions."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from threading import Lock
from typing import Any, Callable
from uuid import uuid4


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class Decision(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"


@dataclass(frozen=True, slots=True)
class ApprovalPolicy:
    id: str
    name: str
    approver_ids: frozenset[str]
    required_approvals: int
    expires_in_minutes: int = 10

    def __post_init__(self) -> None:
        if not self.id.strip() or not self.name.strip():
            raise ValueError("policy id and name are required")
        if not self.approver_ids:
            raise ValueError("a policy must contain at least one approver")
        if not 1 <= self.required_approvals <= len(self.approver_ids):
            raise ValueError("required_approvals must be between 1 and the number of approvers")
        if self.expires_in_minutes <= 0:
            raise ValueError("expires_in_minutes must be positive")


@dataclass(frozen=True, slots=True)
class ApprovalResponse:
    approver_id: str
    decision: Decision
    responded_at: datetime
    comment: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "approver_id": self.approver_id,
            "decision": self.decision.value,
            "responded_at": self.responded_at.isoformat(),
            "comment": self.comment,
        }


@dataclass(slots=True)
class ApprovalRequest:
    id: str
    policy: ApprovalPolicy
    requester_id: str
    action_type: str
    action_payload: dict[str, Any]
    action_hash: str
    created_at: datetime
    expires_at: datetime
    status: ApprovalStatus = ApprovalStatus.PENDING
    responses: list[ApprovalResponse] = field(default_factory=list)

    @property
    def approval_count(self) -> int:
        return sum(response.decision is Decision.APPROVE for response in self.responses)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "policy": {
                "id": self.policy.id,
                "name": self.policy.name,
                "approver_ids": sorted(self.policy.approver_ids),
                "required_approvals": self.policy.required_approvals,
            },
            "requester_id": self.requester_id,
            "action_type": self.action_type,
            "action_payload": self.action_payload,
            "action_hash": self.action_hash,
            "created_at": self.created_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "status": self.status.value,
            "approval_count": self.approval_count,
            "responses": [response.to_dict() for response in self.responses],
        }


class ApprovalEngine:
    """Manages threshold requests; persistence can replace this in-memory store."""

    def __init__(self, clock: Callable[[], datetime] | None = None) -> None:
        self._clock = clock or (lambda: datetime.now(UTC))
        self._policies: dict[str, ApprovalPolicy] = {}
        self._requests: dict[str, ApprovalRequest] = {}
        self._lock = Lock()

    def register_policy(self, policy: ApprovalPolicy) -> ApprovalPolicy:
        with self._lock:
            if policy.id in self._policies:
                raise ValueError(f"policy '{policy.id}' already exists")
            self._policies[policy.id] = policy
            return policy

    def create_request(self, *, policy_id: str, requester_id: str, action_type: str, action_payload: dict[str, Any]) -> ApprovalRequest:
        if not requester_id.strip() or not action_type.strip():
            raise ValueError("requester_id and action_type are required")
        with self._lock:
            policy = self._policies.get(policy_id)
            if policy is None:
                raise ValueError(f"policy '{policy_id}' was not found")
            if requester_id in policy.approver_ids:
                raise ValueError("requester cannot approve their own request")
            created_at = self._clock()
            request = ApprovalRequest(
                id=str(uuid4()),
                policy=policy,
                requester_id=requester_id,
                action_type=action_type,
                action_payload=action_payload,
                action_hash=self._hash_action(action_payload),
                created_at=created_at,
                expires_at=created_at + timedelta(minutes=policy.expires_in_minutes),
            )
            self._requests[request.id] = request
            return request

    def respond(self, *, request_id: str, approver_id: str, decision: Decision, comment: str | None = None) -> ApprovalRequest:
        if not approver_id.strip():
            raise ValueError("approver_id is required")
        with self._lock:
            request = self._get_request(request_id)
            self._expire_if_needed(request)
            if request.status is not ApprovalStatus.PENDING:
                raise ValueError(f"request is {request.status.value} and can no longer be changed")
            if approver_id not in request.policy.approver_ids:
                raise ValueError("approver is not permitted by this policy")
            if any(response.approver_id == approver_id for response in request.responses):
                raise ValueError("approver has already responded to this request")

            response = ApprovalResponse(approver_id, decision, self._clock(), comment.strip() if comment else None)
            request.responses.append(response)
            if decision is Decision.REJECT:
                request.status = ApprovalStatus.REJECTED
            elif request.approval_count >= request.policy.required_approvals:
                request.status = ApprovalStatus.APPROVED
            return request

    def get_request(self, request_id: str) -> ApprovalRequest:
        with self._lock:
            request = self._get_request(request_id)
            self._expire_if_needed(request)
            return request

    def pending_for(self, approver_id: str) -> tuple[ApprovalRequest, ...]:
        with self._lock:
            pending: list[ApprovalRequest] = []
            for request in self._requests.values():
                self._expire_if_needed(request)
                has_responded = any(response.approver_id == approver_id for response in request.responses)
                if request.status is ApprovalStatus.PENDING and approver_id in request.policy.approver_ids and not has_responded:
                    pending.append(request)
            return tuple(pending)

    def _get_request(self, request_id: str) -> ApprovalRequest:
        request = self._requests.get(request_id)
        if request is None:
            raise ValueError(f"approval request '{request_id}' was not found")
        return request

    def _expire_if_needed(self, request: ApprovalRequest) -> None:
        if request.status is ApprovalStatus.PENDING and self._clock() >= request.expires_at:
            request.status = ApprovalStatus.EXPIRED

    @staticmethod
    def _hash_action(action_payload: dict[str, Any]) -> str:
        canonical_payload = json.dumps(action_payload, sort_keys=True, separators=(",", ":"), default=str)
        return hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest()
