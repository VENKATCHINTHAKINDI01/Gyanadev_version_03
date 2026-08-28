"""
api/routes/quiz.py — Quiz / assessment mode.

GET  /api/v1/quiz/{book}   — generate a multiple-choice quiz from verse
                              chunks already indexed in Qdrant for that book.
POST /api/v1/quiz/submit   — grade a completed quiz against the hidden
                              server-side answer key and update the
                              student's knowledge score.

No `from __future__ import annotations` here — same slowapi/Pydantic
forward-ref gotcha documented in guru.py/auth/routes.py's docstrings.

Question generation is template-based off chunk metadata (section_name,
characters, topics — see ingestion/chunker.py) rather than an LLM call per
question, to keep this cheap given Phase 2 just added response caching
elsewhere for the same cost-consciousness reason.

The correct answer index is never sent to the client: each generated quiz
is held server-side in an in-process TTL cache (rag/cache.py::TTLCache,
same pattern as the pipeline's answer cache) keyed by a random quiz_id,
and is deleted once submitted so a quiz can't be replayed for a better
score by resubmitting.
"""
import asyncio
import logging
import random
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from api.rate_limit import limiter
from auth.routes import get_current_student
from db.mongo_store import AsyncMongoStore
from ingestion.chunker import Book, CHARACTERS, TOPICS, get_section_map
from rag.cache import TTLCache

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/quiz", tags=["quiz"])

VALID_BOOKS = {"bhagavad_gita", "mahabharata", "ramayana"}
BOOK_DISPLAY = {
    "bhagavad_gita": "Bhagavad Gita",
    "mahabharata": "Mahabharata",
    "ramayana": "Ramayana",
}
SECTION_UNIT = {
    "bhagavad_gita": "chapter",
    "mahabharata": "parva",
    "ramayana": "kanda",
}
SNIPPET_MAX_CHARS = 260

# Per-process store of {quiz_id: {student_id, book, answer_key, citations}},
# same per-process trade-off as rag/cache.py's answer cache — see
# PROGRESS.md Phase 2 note on multi-worker deployments.
_quiz_cache = TTLCache(ttl_seconds=1800, max_size=200)


def get_mongo(request: Request) -> AsyncMongoStore:
    """The single Motor client created in api/main.py::lifespan — see
    PROGRESS.md Phase 1 (Mongo client consolidation)."""
    return request.app.state.mongo


class QuizAnswerItem(BaseModel):
    id: str
    selected_index: int = Field(..., ge=0)


class QuizSubmitRequest(BaseModel):
    quiz_id: str
    answers: list[QuizAnswerItem]


def _snippet(text: str) -> str:
    text = " ".join(text.split())
    if len(text) <= SNIPPET_MAX_CHARS:
        return text
    return text[:SNIPPET_MAX_CHARS].rsplit(" ", 1)[0] + "…"


def _build_question(payload: dict, book: str) -> Optional[dict]:
    """Builds one multiple-choice question from a single verse chunk's
    existing metadata. Returns None if the chunk doesn't carry enough
    metadata (or the book's reference pools are too small) to build a
    fair 4-option question."""
    book_enum = Book(book)
    snippet = _snippet(payload.get("clean_text") or payload.get("text", ""))
    if not snippet:
        return None

    candidates = []

    section_name = payload.get("section_name")
    if section_name:
        pool = [n for n in get_section_map(book_enum).values() if n != section_name]
        if len(pool) >= 3:
            candidates.append(("section", section_name, pool))

    chars = payload.get("characters") or []
    char_pool = [c for c in CHARACTERS.get(book_enum, []) if c not in chars]
    if chars and len(char_pool) >= 3:
        candidates.append(("character", random.choice(chars), char_pool))

    topics = payload.get("topics") or []
    topic_pool = [t for t in TOPICS if t not in topics]
    if topics and len(topic_pool) >= 3:
        candidates.append(("topic", random.choice(topics), topic_pool))

    if not candidates:
        return None

    qtype, correct, pool = random.choice(candidates)
    options = random.sample(pool, 3) + [correct]
    random.shuffle(options)
    correct_index = options.index(correct)
    if qtype == "topic":
        options = [o.title() for o in options]

    unit = SECTION_UNIT.get(book, "section")
    prompts = {
        "section": (
            f'Read this passage from the {BOOK_DISPLAY.get(book, book)}:\n\n'
            f'"{snippet}"\n\nWhich {unit} is it from?'
        ),
        "character": (
            f'Read this passage:\n\n"{snippet}"\n\n'
            f"Which character is closely connected to this passage?"
        ),
        "topic": (
            f'Read this passage:\n\n"{snippet}"\n\nWhat is this passage mainly about?'
        ),
    }

    return {
        "id": uuid4().hex,
        "type": qtype,
        "prompt": prompts[qtype],
        "options": options,
        "_correct_index": correct_index,
        "_citation": payload.get("source_citation", ""),
    }


@router.get("/{book}")
@limiter.limit("10/minute")
async def get_quiz(
    request: Request,
    book: str,
    count: int = Query(5, ge=1, le=10),
    student=Depends(get_current_student),
):
    if book not in VALID_BOOKS:
        raise HTTPException(404, "Unknown book. Choose bhagavad_gita, mahabharata, or ramayana.")

    pipeline = request.app.state.pipeline
    payloads = await asyncio.to_thread(pipeline.qdrant.sample_chunks, book, max(count * 8, 40))
    if not payloads:
        raise HTTPException(
            404,
            f"We don't have enough saved verses for a {BOOK_DISPLAY.get(book, book)} "
            "quiz yet — try Bhagavad Gita!",
        )

    random.shuffle(payloads)
    built = []
    for payload in payloads:
        if len(built) >= count:
            break
        q = _build_question(payload, book)
        if q:
            built.append(q)

    if not built:
        raise HTTPException(
            404,
            f"We couldn't build quiz questions for {BOOK_DISPLAY.get(book, book)} yet — "
            "try again later!",
        )

    answer_key = {}
    citations = {}
    client_questions = []
    for q in built:
        answer_key[q["id"]] = q["_correct_index"]
        citations[q["id"]] = q["_citation"]
        client_questions.append({
            "id": q["id"],
            "type": q["type"],
            "prompt": q["prompt"],
            "options": q["options"],
        })

    quiz_id = uuid4().hex
    _quiz_cache.set(quiz_id, {
        "student_id": student["student_id"],
        "book": book,
        "answer_key": answer_key,
        "citations": citations,
    })

    return {
        "quiz_id": quiz_id,
        "book": book,
        "questions": client_questions,
    }


@router.post("/submit")
@limiter.limit("20/minute")
async def submit_quiz(
    request: Request,
    body: QuizSubmitRequest,
    student=Depends(get_current_student),
    mongo: AsyncMongoStore = Depends(get_mongo),
):
    quiz = _quiz_cache.get(body.quiz_id)
    if quiz is None:
        raise HTTPException(
            404,
            "This quiz has expired or was already submitted. Please start a new one!",
        )
    if quiz["student_id"] != student["student_id"]:
        raise HTTPException(403, "This quiz belongs to a different student.")

    answer_key: dict = quiz["answer_key"]
    citations: dict = quiz["citations"]
    total = len(answer_key)

    results = []
    seen = set()
    correct_count = 0
    for a in body.answers:
        if a.id not in answer_key or a.id in seen:
            continue
        seen.add(a.id)
        is_correct = a.selected_index == answer_key[a.id]
        if is_correct:
            correct_count += 1
        results.append({
            "id": a.id,
            "correct": is_correct,
            "correct_index": answer_key[a.id],
            "citation": citations.get(a.id, ""),
        })

    score = round((correct_count / total) * 100, 1) if total else 0.0

    await mongo.record_quiz_attempt(
        student_id=student["student_id"],
        book=quiz["book"],
        score=score,
        correct_count=correct_count,
        total_questions=total,
    )
    # Modest, proportional knowledge bump — same MongoStore.update_scores
    # path the real chat pipeline uses (memory/session_manager.py), not a
    # new scoring mechanism. Up to +5 knowledge points for a perfect quiz.
    knowledge_delta = round((score / 100) * 5, 2)
    await mongo.update_scores(
        student_id=student["student_id"],
        knowledge_delta=knowledge_delta,
        enthusiasm_delta=0,
    )

    _quiz_cache.delete(body.quiz_id)

    return {
        "quiz_id": body.quiz_id,
        "book": quiz["book"],
        "score": score,
        "correct_count": correct_count,
        "total_questions": total,
        "results": results,
    }
