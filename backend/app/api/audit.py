"""HTTP boundary for the tamper-evident audit ledger."""

from typing import Any

from fastapi import APIRouter, HTTPException

from app.audit import AuditLedger

router = APIRouter(prefix="/api/v1/audit", tags=["audit"])
ledger = AuditLedger()


@router.post("/events", status_code=201)
def create_event(payload: dict[str, Any]) -> dict[str, Any]:
    """Record a security event in the hash-linked ledger."""
    allowed_fields = {"actor_id", "event_type", "payload"}
    unexpected_fields = set(payload) - allowed_fields
    if unexpected_fields:
        raise HTTPException(status_code=422, detail=f"Unsupported field(s): {', '.join(sorted(unexpected_fields))}")
    try:
        event = ledger.append(
            actor_id=str(payload.get("actor_id", "")),
            event_type=str(payload.get("event_type", "")),
            payload=payload.get("payload") or {},
        )
        return event.to_dict()
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("/events")
def list_events() -> list[dict[str, Any]]:
    """Return events in append order."""
    return [event.to_dict() for event in ledger.events()]


@router.get("/verify")
def verify_ledger() -> dict[str, Any]:
    """Return integrity status for every audit event currently in the ledger."""
    return ledger.verify().to_dict()
