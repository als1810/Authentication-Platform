"""HTTP boundary for explainable risk decisions."""

from typing import Any

from fastapi import APIRouter, HTTPException

from app.risk import LoginContext, RiskEngine

router = APIRouter(prefix="/api/v1/risk", tags=["risk"])
engine = RiskEngine()


@router.post("/evaluate")
def evaluate_risk(payload: dict[str, Any]) -> dict[str, object]:
    """Evaluate a trusted login context and return the full score breakdown."""
    allowed_fields = set(LoginContext.__dataclass_fields__)
    unexpected_fields = set(payload) - allowed_fields
    if unexpected_fields:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported context field(s): {', '.join(sorted(unexpected_fields))}",
        )
    try:
        context = LoginContext(**payload)
        return engine.evaluate(context).to_dict()
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
