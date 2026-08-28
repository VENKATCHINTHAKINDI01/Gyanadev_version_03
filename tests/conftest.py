"""
tests/conftest.py — Shared fixtures for route-level/integration tests
(tests/test_routes.py, test_pipeline.py, test_retriever.py,
test_concurrency.py). tests/test_all.py's isolated unit tests don't use
these fixtures and keep faking sys.modules the way they always have.

Required Settings() env vars are set here, at collection time, before
anything imports `api.main` (which calls `get_settings()` at import time)
so the app can be constructed against fake-but-valid credentials — no real
Mongo/Qdrant/Sarvam network access happens anywhere in this file or the
fixtures it exposes.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

os.environ.setdefault("SARVAM_API_KEY", "gsk_test_key_not_a_real_credential")
os.environ.setdefault("QDRANT_URL", "http://qdrant.invalid:6333")
os.environ.setdefault("QDRANT_API_KEY", "test-qdrant-key")
os.environ.setdefault("MONGODB_URI", "mongodb://mongo.invalid:27017")
os.environ.setdefault("JWT_SECRET_KEY", "test-jwt-secret-key-at-least-32-chars-long")
os.environ.setdefault("CORS_ORIGINS", "http://localhost:5173")

from api.config import get_settings  # noqa: E402
from auth.models import create_access_token, hash_password  # noqa: E402
from db.schemas import new_student_doc  # noqa: E402
from rag.retriever import RetrievedChunk  # noqa: E402


# ── Fake Mongo (in-memory, mirrors AsyncMongoStore's method surface) ──────

class FakeMongo:
    """Stands in for db.mongo_store.AsyncMongoStore in tests — same async
    method signatures, backed by plain dicts/lists instead of a real Motor
    connection, so route/pipeline code under test runs unmodified."""

    def __init__(self):
        self.students: dict[str, dict] = {}
        self.by_email: dict[str, str] = {}
        self.history: dict[str, list[dict]] = {}
        self.pronunciation_log: list[dict] = []
        self.quiz_attempts: list[dict] = []
        self.db = MagicMock()
        self.db.command = AsyncMock(return_value={"ok": 1})
        # /ready pings via mongo.client.admin.command, not mongo.db.command
        self.client = MagicMock()
        self.client.admin.command = AsyncMock(return_value={"ok": 1})

    def add_student(self, student: dict) -> None:
        self.students[student["student_id"]] = student
        self.by_email[student["email"]] = student["student_id"]

    async def create_student(self, student: dict) -> str:
        student = dict(student)
        student.setdefault("created_at", datetime.now(timezone.utc))
        student.setdefault("updated_at", datetime.now(timezone.utc))
        self.add_student(student)
        return student["student_id"]

    async def get_student(self, student_id: str) -> dict | None:
        return self.students.get(student_id)

    async def get_student_by_email(self, email: str) -> dict | None:
        sid = self.by_email.get(email)
        return self.students.get(sid) if sid else None

    async def update_student(self, student_id: str, updates: dict) -> None:
        student = self.students.get(student_id)
        if student:
            student.update(updates)

    async def save_message(self, student_id, role, content, metadata=None) -> None:
        self.history.setdefault(student_id, []).append({
            "role": role, "content": content,
            "timestamp": datetime.now(timezone.utc), **(metadata or {}),
        })

    async def get_history(self, student_id: str, last_n: int = 20) -> list[dict]:
        return self.history.get(student_id, [])[-last_n:]

    async def update_last_topic(self, student_id, book, topic, character=None) -> None:
        student = self.students.get(student_id)
        if student:
            student["last_book"] = book
            student["last_topic"] = topic
            student["last_character"] = character

    async def update_scores(self, student_id, enthusiasm_delta=0, knowledge_delta=0) -> None:
        student = self.students.get(student_id)
        if not student:
            return
        scores = student.setdefault("scores", {})
        scores["enthusiasm"] = scores.get("enthusiasm", 50.0) + enthusiasm_delta
        scores["knowledge"] = scores.get("knowledge", 0.0) + knowledge_delta
        scores["total_interactions"] = scores.get("total_interactions", 0) + 1

    async def update_streak(self, student_id: str) -> int:
        student = self.students.get(student_id)
        if not student:
            return 0
        student["streak"] = student.get("streak", 0) + 1
        return student["streak"]

    async def log_pronunciation_error(self, student_id, wrong_word, correct_word, context) -> None:
        self.pronunciation_log.append({
            "student_id": student_id, "wrong_word": wrong_word,
            "correct_word": correct_word, "context": context,
        })

    async def get_common_errors(self, student_id: str, limit: int = 5) -> list[dict]:
        grouped: dict[str, dict] = {}
        for e in self.pronunciation_log:
            if e["student_id"] != student_id:
                continue
            g = grouped.setdefault(e["wrong_word"], {
                "_id": e["wrong_word"], "correct": e["correct_word"], "count": 0,
            })
            g["count"] += 1
        return sorted(grouped.values(), key=lambda x: -x["count"])[:limit]

    async def record_quiz_attempt(self, student_id, book, score, correct_count, total_questions) -> None:
        self.quiz_attempts.append({
            "student_id": student_id, "book": book, "score": score,
            "correct_count": correct_count, "total_questions": total_questions,
            "created_at": datetime.now(timezone.utc),
        })

    async def get_quiz_stats(self, student_id: str) -> dict:
        attempts = [a for a in self.quiz_attempts if a["student_id"] == student_id]
        perfect = [a for a in attempts if a["score"] >= 100]
        return {
            "total_quizzes": len(attempts),
            "best_score": max((a["score"] for a in attempts), default=0.0),
            "perfect_count": len(perfect),
            "first_attempt_at": attempts[0]["created_at"] if attempts else None,
            "first_perfect_at": perfect[0]["created_at"] if perfect else None,
            "fifth_attempt_at": attempts[4]["created_at"] if len(attempts) >= 5 else None,
        }

    def close(self) -> None:
        pass


# ── Fake LLM + retriever (rag/pipeline.py's injection points) ────────────

class FakeGroqClient:
    """Stands in for groq_client.client.GroqClient — same async method
    surface Guru/HybridRetriever call, no real Sarvam HTTP calls."""

    def __init__(self, answer: str = "Arjuna was the third Pandava, a great warrior known for his skill with the bow. 📖 From: Bhagavad Gita — Chapter 1"):
        self.generate_with_history = AsyncMock(return_value=answer)
        self.generate = AsyncMock(return_value=answer)
        self.stream_chunks = ["Arjuna was ", "the third Pandava, ", "a great warrior. ", "📖 From: Bhagavad Gita — Chapter 1"]

    async def stream_with_history(self, system_prompt, history, user_message):
        for tok in self.stream_chunks:
            yield tok

    def embed_query(self, query: str) -> list[float]:
        return [0.01] * 384

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[0.01] * 384 for _ in texts]


class FakeRetriever:
    def __init__(self, chunks: list[RetrievedChunk] | None = None):
        self.chunks = chunks if chunks is not None else [make_chunk()]
        self.calls: list[dict] = []

    def retrieve(self, query, book_filter=None, top_k=None):
        self.calls.append({"query": query, "book_filter": book_filter, "top_k": top_k})
        return self.chunks


def make_chunk(**overrides: Any) -> RetrievedChunk:
    base = dict(
        chunk_id="chunk-1",
        text="Arjuna was the third Pandava, a great warrior known for his skill with the bow.",
        book="bhagavad_gita",
        section_name="Chapter 1",
        section_number=1,
        verse_start=1,
        verse_end=2,
        characters=["Arjuna"],
        topics=["war"],
        source_citation="Bhagavad Gita — Chapter 1",
        inline_ref="BG.1.1",
        dense_score=0.9,
        bm25_score=0.5,
        hybrid_score=0.8,
    )
    base.update(overrides)
    return RetrievedChunk(**base)


def make_fake_qdrant(stats: dict | None = None, sample_payloads: list[dict] | None = None) -> MagicMock:
    qdrant = MagicMock()
    qdrant.get_stats.return_value = stats or {"total_chunks": 42, "collection": "book_chunks", "embed_dim": 384}
    qdrant.sample_chunks.return_value = sample_payloads or []
    return qdrant


def build_test_pipeline(settings, mongo, chunks: list[RetrievedChunk] | None = None, answer: str | None = None):
    """Builds a *real* GyanadevaRAGPipeline (so scope guard, faithfulness
    check, caching, and score updates all genuinely run) with only the
    network-touching properties (retriever/llm/qdrant) pre-set to fakes —
    see PROGRESS.md Phase 5 note on route-level test boundaries."""
    from rag.pipeline import GyanadevaRAGPipeline

    pipeline = GyanadevaRAGPipeline(settings=settings, mongo=mongo)
    kwargs = {} if answer is None else {"answer": answer}
    pipeline._llm = FakeGroqClient(**kwargs)
    pipeline._retriever = FakeRetriever(chunks)
    pipeline._qdrant = make_fake_qdrant()
    return pipeline


# ── Fixtures ───────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    from api.rate_limit import limiter
    limiter.reset()
    yield
    limiter.reset()


@pytest.fixture
def fake_mongo() -> FakeMongo:
    return FakeMongo()


@pytest.fixture
def settings():
    return get_settings()


@pytest.fixture
def app_client(monkeypatch, fake_mongo):
    """A TestClient wired to the real FastAPI app, with AsyncMongoStore/
    GyanadevaRAGPipeline construction intercepted at api.main's lifespan so
    no real Mongo/Qdrant connection is attempted anywhere in the test
    process. Yields (client, fake_mongo, pipeline_holder) — pipeline_holder
    is a 1-item list populated once lifespan runs, so tests can reach in and
    tweak the fake LLM/retriever per-test."""
    import api.main as main_mod

    pipeline_holder: list = []

    def _mongo_factory(uri, db_name):
        return fake_mongo

    def _pipeline_factory(settings, mongo):
        pipeline = build_test_pipeline(settings, mongo)
        pipeline_holder.append(pipeline)
        return pipeline

    monkeypatch.setattr(main_mod, "AsyncMongoStore", _mongo_factory)
    monkeypatch.setattr(main_mod, "GyanadevaRAGPipeline", _pipeline_factory)

    from fastapi.testclient import TestClient
    with TestClient(main_mod.app) as client:
        # lifespan's warm-up (_warm_pipeline) already made one retrieve()
        # call before any test code runs — clear it so retrieval-call
        # assertions in tests reflect only that test's own requests.
        pipeline_holder[0]._retriever.calls.clear()
        yield client, fake_mongo, pipeline_holder


def make_student(student_id: str = "stu-1", email: str = "arjun@test.com", **overrides) -> dict:
    doc = new_student_doc(
        student_id=student_id,
        name=overrides.pop("name", "Arjun Kumar"),
        email=email,
        password_hash=hash_password("Sup3rSecret!"),
        age=overrides.pop("age", 12),
        preferred_language=overrides.pop("preferred_language", "en"),
    )
    doc.update(overrides)
    return doc


def auth_headers(student_id: str) -> dict:
    settings = get_settings()
    token = create_access_token(
        student_id=student_id,
        secret_key=settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
        expire_minutes=settings.jwt_expire_minutes,
    )
    return {"Authorization": f"Bearer {token}"}
