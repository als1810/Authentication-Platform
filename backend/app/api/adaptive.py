"""Routes for the end-to-end adaptive login journey."""

from typing import Any

from fastapi import APIRouter, HTTPException

from app.api.approval import engine as approval_engine
from app.api.audit import ledger
from app.api.auth import service as auth_service
from app.approval import Decision
from app.auth.adaptive import AdaptiveLoginService
from app.risk import LoginContext, RiskEngine

router = APIRouter(prefix="/api/v1/adaptive-login", tags=["adaptive authentication"])
service = AdaptiveLoginService(auth=auth_service, risk=RiskEngine(), approvals=approval_engine, audit=ledger)


@router.post("/start")
def start_login(payload: dict[str, Any]) -> dict[str, Any]:
    context_fields = set(LoginContext.__dataclass_fields__)
    context = payload.get("context", {})
    if not isinstance(context, dict) or set(context) - context_fields:
        raise HTTPException(status_code=422, detail="context contains unsupported risk fields")
    try:
        result = service.start(
            email=str(payload.get("email", "")),
            password=str(payload.get("password", "")),
            totp_code=str(payload.get("totp_code", "")),
            context=LoginContext(**context),
            approval_policy_id=payload.get("approval_policy_id"),
        )
        return result.to_dict()
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/approvals/{request_id}/respond")
def respond_to_approval(request_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    try:
        result = service.respond_to_approval(
            request_id=request_id,
            approver_id=str(payload.get("approver_id", "")),
            decision=Decision(str(payload.get("decision", ""))),
            comment=payload.get("comment"),
        )
        return result.to_dict() if result else {"status": "approval_pending_or_rejected"}
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
