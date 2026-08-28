"""
api/routes/guru.py — Guru endpoints.

No `from __future__ import annotations` here — see the note in
auth/routes.py's docstring: it breaks slowapi-decorated routes' Pydantic
body-model resolution. `Optional[str]` is used instead of `str | None` in
AskRequest so this stays Python 3.9-compatible without it.
"""
import json
import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from api.rate_limit import limiter
from auth.routes import get_current_student
from rag.pipeline import GyanadevaRAGPipeline

router = APIRouter(prefix="/api/v1/guru", tags=["guru"])
logger = logging.getLogger(__name__)

# Children's questions here are typically a sentence or two; 1000 chars is
# generous headroom while ruling out multi-KB payloads with no legitimate
# use case for this endpoint.
MAX_QUESTION_LENGTH = 1000


def get_pipeline(request: Request) -> GyanadevaRAGPipeline:
    """The single pipeline instance created in api/main.py::lifespan.

    Both /ask and /ask/stream route through GyanadevaRAGPipeline.answer()/
    answer_stream() so the scope guard, faithfulness check, score/streak
    updates, and pronunciation-log persistence always run — see
    PROGRESS.md Phase 1.
    """
    return request.app.state.pipeline


class AskRequest(BaseModel):
    question: str = Field(..., max_length=MAX_QUESTION_LENGTH)
    language: str = "en"
    book_filter: Optional[str] = None


@router.get("/welcome")
async def get_welcome(student=Depends(get_current_student)):
    try:
        name = student.get("name", "Student").split()[0]
        last_topic = student.get("last_topic", "")
        last_book = {
            "mahabharata": "Mahabharata", "ramayana": "Ramayana",
            "bhagavad_gita": "Bhagavad Gita",
        }.get(student.get("last_book", ""), "our sacred texts")
        streak = student.get("streak", 0)
        msg = f"Welcome back, {name}-ji! "
        if streak > 1:
            msg += f"You have been learning for {streak} days — wonderful! "
        if last_topic and last_topic != "the introduction":
            msg += f"Last time we explored {last_topic} from the {last_book}. Shall we continue?"
        else:
            msg += "What would you like to learn today from the Mahabharata, Ramayana, or Bhagavad Gita?"
        return {"message": msg, "student_name": name, "streak": streak}
    except Exception:
        logger.warning("Welcome message build failed, using generic fallback", exc_info=True)
        return {"message": "Welcome! What would you like to learn today?", "streak": 0}


@router.post("/ask")
@limiter.limit("20/minute")
async def ask_guru(
    request: Request,
    body: AskRequest,
    student=Depends(get_current_student),
    pipeline: GyanadevaRAGPipeline = Depends(get_pipeline),
):
    if not body.question.strip():
        raise HTTPException(400, "Question cannot be empty")
    language = body.language or student.get("preferred_language", "en")
    try:
        result = await pipeline.answer(
            student_id=student["student_id"],
            question=body.question,
            language=language,
            book_filter=body.book_filter,
        )
        return {
            "answer": result.answer,
            "language": result.language,
            "sources": result.sources,
            "is_grounded": result.is_grounded,
            "latency_ms": result.latency_ms,
        }
    except Exception as e:
        logger.error(f"Guru ask error: {e}", exc_info=True)
        raise HTTPException(500, "Something went wrong while preparing your answer. Please try again.")


@router.post("/ask/stream")
@limiter.limit("20/minute")
async def ask_guru_stream(
    request: Request,
    body: AskRequest,
    student=Depends(get_current_student),
    pipeline: GyanadevaRAGPipeline = Depends(get_pipeline),
):
    if not body.question.strip():
        raise HTTPException(400, "Question cannot be empty")
    language = body.language or student.get("preferred_language", "en")

    async def event_stream():
        try:
            async for chunk in pipeline.answer_stream(
                student_id=student["student_id"],
                question=body.question,
                language=language,
                book_filter=body.book_filter,
            ):
                # JSON-encode, don't interpolate raw. SSE treats a newline as a
                # field separator, so a chunk containing one (the model often
                # emits a leading "\n", and paragraph breaks mid-answer) produced
                # `data: ` followed by a bare line the client discarded — silently
                # deleting text from the child's answer, sometimes mid-word.
                yield f"data: {json.dumps(chunk)}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as e:
            logger.error(f"Guru stream error: {e}", exc_info=True)
            yield "data: [ERROR]\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
