"""api/main.py — FastAPI application."""
from __future__ import annotations
import asyncio
import contextvars
import logging
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from api.config import get_settings
from api.rate_limit import limiter
from db.mongo_store import AsyncMongoStore
from rag.pipeline import GyanadevaRAGPipeline

# Request-correlation ID: set per-request by RequestIDMiddleware, read by
# RequestIDLogFilter so every log line emitted while handling a request can
# be tied back to that request, without threading a request object through
# every function call.
request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")


class RequestIDLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


class StreamAwareGZipMiddleware:
    """GZip everything except Server-Sent Event streams.

    Starlette's GZipMiddleware buffers the response body until it reaches
    `minimum_size` before deciding whether to compress. For an SSE endpoint that
    means the whole answer is held back and delivered in one burst at the end —
    measured: with `Accept-Encoding: gzip` (which every browser sends) all chunks
    arrived at 11.2s with 0.0s spread, versus first-token-at-2.6s and a 5.9s
    spread without it. That silently defeated streaming for every real user, so
    SSE paths bypass compression entirely; everything else still gets gzipped.
    """

    def __init__(self, app, minimum_size: int = 1000):
        self.app = app
        self._gzip = GZipMiddleware(app, minimum_size=minimum_size)

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http" and scope.get("path", "").endswith("/stream"):
            await self.app(scope, receive, send)
        else:
            await self._gzip(scope, receive, send)


class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        rid = str(uuid.uuid4())
        token = request_id_var.set(rid)
        request.state.request_id = rid
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = rid
        return response


logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s:%(name)s:[%(request_id)s]:%(message)s",
)
for _handler in logging.getLogger().handlers:
    _handler.addFilter(RequestIDLogFilter())
logger = logging.getLogger("api.main")


def _warm_pipeline(pipeline: GyanadevaRAGPipeline) -> None:
    """Loads the embedding model and builds the BM25 index eagerly.

    retriever.retrieve() already embeds the query (loading the local
    sentence-transformers model on first use) and builds the BM25 index
    via a full Qdrant scroll if it isn't built yet — one call warms both.
    """
    pipeline.retriever.retrieve(query="Krishna", top_k=1)


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    logger.info("🚀 GyanaDev API starting")
    logger.info(f"   LLM  : {s.groq_llm_model}")
    logger.info(f"   Embed: all-MiniLM-L6-v2 (local)")
    logger.info(f"   VDB  : Qdrant ({s.qdrant_collection})")
    logger.info(f"   Mem  : MongoDB ({s.mongodb_db})")

    mongo = AsyncMongoStore(uri=s.mongodb_uri, db_name=s.mongodb_db)
    app.state.mongo = mongo

    pipeline = GyanadevaRAGPipeline(settings=s, mongo=mongo)
    app.state.pipeline = pipeline

    try:
        await asyncio.to_thread(_warm_pipeline, pipeline)
        logger.info("   Warm : embedding model + BM25 index ready")
    except Exception:
        logger.warning("Startup warm-up failed — will lazy-load on first request", exc_info=True)

    yield

    mongo.close()
    logger.info("👋 GyanaDev shutting down")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="GyanaDev API", version="1.0.0", lifespan=lifespan)

    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    cors_list = settings.cors_origin_list
    allow_all = "*" in settings.cors_origins or not cors_list

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if allow_all else cors_list,
        allow_origin_regex=r".*" if allow_all else r"http://(localhost|127\.0\.0\.1)(:[0-9]+)?",
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(StreamAwareGZipMiddleware, minimum_size=1000)
    app.add_middleware(SlowAPIMiddleware)
    app.add_middleware(RequestIDMiddleware)

    from api.routes.health  import router as health_router
    from api.routes.guru    import router as guru_router
    from api.routes.audio   import router as audio_router
    from api.routes.profile import router as profile_router
    from api.routes.quiz    import router as quiz_router
    from auth.routes        import router as auth_router

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(guru_router)
    app.include_router(audio_router)
    app.include_router(profile_router)
    app.include_router(quiz_router)
    return app

app = create_app()
