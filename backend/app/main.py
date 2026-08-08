from fastapi import FastAPI

app = FastAPI(
    title="Project ALS API",
    version="0.1.0",
    description="Adaptive authentication and approval platform.",
)


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Return a lightweight service health response."""
    return {"status": "ok", "service": "project-als"}
