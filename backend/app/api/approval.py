"""HTTP routes for policy-driven approval requests."""

from typing import Any

from fastapi import APIRouter, HTTPException

from app.approval import ApprovalEngine, ApprovalPolicy, Decision

router = APIRouter(prefix="/api/v1/approvals", tags=["approvals"])
engine = ApprovalEngine()

try:
    engine.register_policy(ApprovalPolicy(
        id="demo-high-risk",
        name="Demo high-risk approvals",
        approver_ids=frozenset({"priya"}),
        required_approvals=1,
    ))
except ValueError:
    pass


@router.post("/policies", status_code=201)
def create_policy(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        policy = ApprovalPolicy(
            id=str(payload.get("id", "")),
            name=str(payload.get("name", "")),
            approver_ids=frozenset(str(value) for value in payload.get("approver_ids", [])),
            required_approvals=int(payload.get("required_approvals", 0)),
            expires_in_minutes=int(payload.get("expires_in_minutes", 10)),
        )
        engine.register_policy(policy)
        return {"id": policy.id, "name": policy.name, "required_approvals": policy.required_approvals}
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/requests", status_code=201)
def create_request(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        request = engine.create_request(
            policy_id=str(payload.get("policy_id", "")),
            requester_id=str(payload.get("requester_id", "")),
            action_type=str(payload.get("action_type", "")),
            action_payload=payload.get("action_payload") or {},
        )
        return request.to_dict()
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/requests/{request_id}/responses")
def respond_to_request(request_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    try:
        request = engine.respond(
            request_id=request_id,
            approver_id=str(payload.get("approver_id", "")),
            decision=Decision(str(payload.get("decision", ""))),
            comment=payload.get("comment"),
        )
        return request.to_dict()
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("/pending/{approver_id}")
def pending_requests(approver_id: str) -> list[dict[str, Any]]:
    return [request.to_dict() for request in engine.pending_for(approver_id)]
