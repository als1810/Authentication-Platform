from fastapi import FastAPI

from app.api.audit import router as audit_router
from app.api.approval import router as approval_router
from app.api.auth import router as auth_router
from app.api.adaptive import router as adaptive_router
from app.api.risk import router as risk_router

app = FastAPI(
    title="Project ALS API",
    version="0.1.0",
    description="Adaptive authentication and approval platform.",
)
app.include_router(risk_router)
app.include_router(audit_router)
app.include_router(approval_router)
app.include_router(auth_router)
app.include_router(adaptive_router)


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Return a lightweight service health response."""
    return {"status": "ok", "service": "project-als"}
