"""api/routes/health.py — Health and readiness checks."""
from __future__ import annotations
import logging
from fastapi import APIRouter, Request
from pydantic import BaseModel

logger = logging.getLogger(__name__)
router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    version: str = "1.0.0"
    service: str = "GyanaDev — AI Guru for Hindu Epics"
    stack: str = "Sarvam AI + Qdrant + MongoDB"


@router.get("/", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get("/ready")
async def readiness(request: Request) -> dict:
    """Check service connections using the shared, pooled clients from
    api/main.py::lifespan — never opens a fresh Qdrant/Mongo connection
    per call. Never returns raw exception text (unauthenticated endpoint)."""
    from api.config import get_settings
    s = get_settings()
    checks: dict[str, str] = {}

    try:
        pipeline = request.app.state.pipeline
        stats = pipeline.qdrant.get_stats()
        checks["qdrant"] = f"ok ({stats['total_chunks']:,} chunks)"
    except Exception:
        logger.error("Qdrant readiness check failed", exc_info=True)
        checks["qdrant"] = "error"

    try:
        mongo = request.app.state.mongo
        await mongo.client.admin.command("ping")
        checks["mongodb"] = "ok"
    except Exception:
        logger.error("MongoDB readiness check failed", exc_info=True)
        checks["mongodb"] = "error"

    # No "groq" check: despite the module name, groq_client/ talks to Sarvam via
    # the OpenAI-compatible SDK and `settings.groq_api_key` is just an alias for
    # the Sarvam key. The old check tested it against Groq's "gsk_" prefix, so it
    # always reported invalid_key and pinned this endpoint to "degraded".
    checks["sarvam"] = "key_present" if s.sarvam_api_key and len(s.sarvam_api_key) > 10 else "missing"

    ok = all("error" not in v and "invalid" not in v and "missing" not in v for v in checks.values())
    return {"status": "ready" if ok else "degraded", "checks": checks}
