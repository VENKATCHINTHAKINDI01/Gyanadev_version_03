"""
rag/pipeline.py — End-to-end RAG pipeline for GyanaDev Guru.
"""
from __future__ import annotations
import asyncio
import logging
import re
import time
from dataclasses import dataclass, field

from api.config import Settings
from db.mongo_store import AsyncMongoStore
from db.qdrant_store import QdrantStore
from groq_client.client import GroqClient
from guru.teacher import Guru
from memory.pronunciation_tracker import PronunciationCoach
from memory.session_manager import SessionManager
from multilingual.sarvam import LanguageDetector
from rag.cache import TTLCache
from rag.guardrails import Guardrails
from rag.retriever import HybridRetriever

logger = logging.getLogger(__name__)

# Verified live against GET https://api.sarvam.ai/v1/models (2026-08-23).
# sarvam-105b is a reasoning model: it spends ~1200 completion tokens on hidden
# reasoning and returns EMPTY content under this app's max_tokens cap, so the
# conversations variant is the default for the child-facing chat flow.
LIVE_SARVAM_MODELS = {"sarvam-105b", "sarvam-105b-conversations"}
DEFAULT_SARVAM_MODEL = "sarvam-105b-conversations"


def _grounding_context(chunks) -> list[str]:
    """Text the answer is allowed to draw on, including each chunk's citation.

    The Guru is told to name its source inline ("In Kishkindha Kanda, Shlokas
    44-45, we hear..."), but those words live in `source_citation`, not in the
    verse text — so checking against text alone marked the Guru's own correct
    citation as an ungrounded invention.
    """
    out = []
    for c in chunks:
        out.append(c.text)
        if c.source_citation:
            out.append(c.source_citation)
    return out


# A follow-up like "why did HE hesitate?" or "what happened then?" carries
# almost no retrievable signal on its own — the subject lives in the previous
# turn. Retrieval never saw the conversation, so "was he still afraid?" fetched
# passages about Utanka, an unrelated character. Rather than spend an extra LLM
# call rewriting the query, we prepend the recent user turns when the question
# looks dependent on them; the added words only steer retrieval and never reach
# the Guru's prompt.
_FOLLOW_UP_MARKERS = re.compile(
    r"\b(he|him|his|she|her|hers|they|them|their|it|its|that|this|those|these|"
    r"then|there|after|next|also|too|again|instead|why|more)\b",
    re.IGNORECASE,
)
_MAX_CONTEXT_TURNS = 2


def _looks_like_follow_up(question: str) -> bool:
    words = question.split()
    # Short questions are usually elliptical ("and then?", "why?"); longer ones
    # that lean on a pronoun still need the antecedent.
    return len(words) <= 12 and bool(_FOLLOW_UP_MARKERS.search(question))


def build_retrieval_query(question: str, history: list[dict]) -> str:
    """Question expanded with recent user turns, for retrieval only."""
    if not history or not _looks_like_follow_up(question):
        return question
    prior = [
        m.get("content", "")
        for m in history
        if m.get("role") == "user" and m.get("content")
    ][-_MAX_CONTEXT_TURNS:]
    if not prior:
        return question
    return " ".join(prior + [question])


def _unique_citations(chunks) -> list[str]:
    """Distinct citations, order preserved.

    The chunker overlaps adjacent chunks by 2 verses, so several distinct
    chunk_ids legitimately share one source_citation — without this the child
    sees the same shloka listed two or three times under one answer.
    """
    seen: set[str] = set()
    out: list[str] = []
    for c in chunks:
        cite = c.source_citation
        if cite and cite not in seen:
            seen.add(cite)
            out.append(cite)
    return out


@dataclass
class GyanadevaResponse:
    answer: str
    sources: list[str]
    language: str
    is_grounded: bool
    faithfulness: float
    is_out_of_scope: bool
    pronunciation_correction: str | None
    latency_ms: dict[str, float] = field(default_factory=dict)


@dataclass
class _TurnSetup:
    """Result of scope-guard + context + retrieval + prompt-building, shared
    between answer() and answer_stream() so they can't drift apart again."""
    language: str
    student: dict = field(default_factory=dict)
    history_messages: list[dict] = field(default_factory=list)
    system_prompt: str = ""
    top_chunks: list = field(default_factory=list)
    pronunciation_note: str | None = None
    out_of_scope: bool = False
    out_of_scope_message: str | None = None
    retrieval_ms: float = 0.0


class GyanadevaRAGPipeline:

    def __init__(self, settings: Settings, mongo: AsyncMongoStore | None = None):
        self.settings = settings
        self._llm: GroqClient | None = None
        self._qdrant: QdrantStore | None = None
        # Prefer the shared client created in api/main.py::lifespan over a
        # private pool — see PROGRESS.md Phase 1 (Mongo client consolidation).
        self._mongo: AsyncMongoStore | None = mongo
        self._retriever: HybridRetriever | None = None
        self._guru: Guru | None = None
        self._guardrails: Guardrails | None = None
        self._session_mgr: SessionManager | None = None
        self._coach: PronunciationCoach | None = None
        self._detector: LanguageDetector | None = None
        # Exact-match FAQ cache, scoped per student — see rag/cache.py. Keyed
        # per-student (not globally) because the system prompt personalizes
        # the answer text with the asking student's first name/teaching
        # level, so a global cache could leak one child's name into another
        # child's answer.
        self._answer_cache = TTLCache(ttl_seconds=1800, max_size=500)

    # ── LLM ────────────────────────────────────────────

    @property
    def llm(self) -> GroqClient:
        if not self._llm:
            model = self.settings.sarvam_llm_model

            # The old whitelist here defaulted to sarvam-m, which Sarvam
            # deprecated (2026-08) — that fallback would have silently pointed
            # every request at a dead model. Keep this list in sync with what
            # `GET https://api.sarvam.ai/v1/models` actually returns.
            if model not in LIVE_SARVAM_MODELS:
                logger.warning(
                    f"Model '{model}' is not a known-live Sarvam model; "
                    f"falling back to '{DEFAULT_SARVAM_MODEL}'"
                )
                model = DEFAULT_SARVAM_MODEL

            self._llm = GroqClient(
                api_key=self.settings.sarvam_api_key,
                llm_model=model,
                embed_model="all-MiniLM-L6-v2",
                temperature=self.settings.groq_temperature,
                max_tokens=self.settings.groq_max_tokens,
            )
        return self._llm

    # ── Stores ─────────────────────────────────────────

    @property
    def qdrant(self) -> QdrantStore:
        if not self._qdrant:
            self._qdrant = QdrantStore(
                url=self.settings.qdrant_url,
                api_key=self.settings.qdrant_api_key,
                collection_name=self.settings.qdrant_collection,
            )
        return self._qdrant

    @property
    def mongo(self) -> AsyncMongoStore:
        if not self._mongo:
            self._mongo = AsyncMongoStore(
                uri=self.settings.mongodb_uri,
                db_name=self.settings.mongodb_db,
            )
        return self._mongo

    # ── Retriever ──────────────────────────────────────

    @property
    def retriever(self) -> HybridRetriever:
        if not self._retriever:
            self._retriever = HybridRetriever(
                qdrant=self.qdrant,
                groq=self.llm,  # ✅ keep param name same (avoid breaking retriever)
                alpha=self.settings.hybrid_alpha,
                top_k=self.settings.top_k_retrieval,
            )
        return self._retriever

    # ── Guru ───────────────────────────────────────────

    @property
    def guru(self) -> Guru:
        if not self._guru:
            self._guru = Guru(groq_client=self.llm)  # ✅ keep param name same
        return self._guru

    # ── Guardrails ─────────────────────────────────────

    @property
    def guardrails(self) -> Guardrails:
        if not self._guardrails:
            self._guardrails = Guardrails(
                min_faithfulness=self.settings.min_faithfulness_score
            )
        return self._guardrails

    # ── Memory ─────────────────────────────────────────

    @property
    def session_mgr(self) -> SessionManager:
        if not self._session_mgr:
            self._session_mgr = SessionManager(mongo=self.mongo)
        return self._session_mgr

    @property
    def coach(self) -> PronunciationCoach:
        if not self._coach:
            self._coach = PronunciationCoach(mongo=self.mongo)
        return self._coach

    # ── Language ───────────────────────────────────────

    @property
    def detector(self) -> LanguageDetector:
        if not self._detector:
            self._detector = LanguageDetector()
        return self._detector

    @staticmethod
    def _cache_key(student_id: str, question: str, language: str, book_filter: str | None) -> str:
        """Cache key for one turn.

        `question` should be the *context-expanded* retrieval query, not the raw
        text: an elliptical follow-up like "what happened next?" means something
        different at each point in a conversation, and keying on the raw words
        would replay the first answer every time it recurs.
        """
        norm_q = " ".join(question.strip().lower().split())
        return f"{student_id}|{norm_q}|{language}|{book_filter or ''}"

    # ── Shared turn setup (scope guard, context, retrieval, prompt) ─────
    # Used by both answer() and answer_stream() so the two entry points
    # can never drift the way rag/pipeline.py and api/routes/guru.py did.

    async def _prepare_turn(
        self,
        student_id: str,
        question: str,
        language: str,
        book_filter: str | None,
    ) -> _TurnSetup:
        if language == "auto":
            language = self.detector.detect(question)

        if not self.guardrails.is_in_scope(question):
            return _TurnSetup(
                language=language,
                out_of_scope=True,
                out_of_scope_message=self.guardrails.out_of_scope_message(language),
            )

        context = await self.session_mgr.get_session_context(student_id)
        student = context.get("student", {})
        history = context.get("history", [])
        teaching_level = context.get("teaching_level", 2)

        pronunciation_note = await self.coach.log_and_build_correction(
            student_id=student_id,
            transcript=question,
            student_name=student.get("name", "Student"),
        )

        # HybridRetriever.retrieve() does CPU-bound sentence-transformers
        # encoding plus a sync Qdrant network call — push it off the event
        # loop so a slow retrieval doesn't stall other concurrent requests.
        t_retrieval = time.perf_counter()
        candidates = await asyncio.to_thread(
            self.retriever.retrieve,
            query=build_retrieval_query(question, history),
            top_k=self.settings.top_k_retrieval,
            book_filter=book_filter,
        )
        retrieval_ms = (time.perf_counter() - t_retrieval) * 1000
        top_chunks = sorted(
            candidates, key=lambda c: c.hybrid_score, reverse=True
        )[: self.settings.top_k_rerank]

        context_text = self.guru.format_context(top_chunks)
        system_prompt = self.guru.build_system_prompt(
            student=student,
            context_passages=context_text,
            teaching_level=teaching_level,
            pronunciation_note=pronunciation_note or "",
            response_language=language,
        )
        history_messages = self.session_mgr.history_to_messages(history, language=language)

        return _TurnSetup(
            language=language,
            student=student,
            history_messages=history_messages,
            system_prompt=system_prompt,
            top_chunks=top_chunks,
            pronunciation_note=pronunciation_note,
            retrieval_ms=retrieval_ms,
        )

    async def _finish_turn(
        self,
        student_id: str,
        question: str,
        setup: _TurnSetup,
        answer_text: str,
    ) -> tuple:
        guardrail = self.guardrails.check_faithfulness(
            query=question,
            answer=answer_text,
            context_chunks=_grounding_context(setup.top_chunks),
            language=setup.language,
        )
        final_text = guardrail.safe_fallback if (not guardrail.is_safe and guardrail.safe_fallback) else answer_text
        top_book = setup.top_chunks[0].book if setup.top_chunks else None

        await self.session_mgr.save_turn(
            student_id=student_id,
            user_message=question,
            assistant_response=final_text,
            book=top_book,
            topic=question[:60],
            sources=_unique_citations(setup.top_chunks),
            language=setup.language,
        )

        quality = self.guru.estimate_response_quality(final_text) if guardrail.is_safe else 0.1
        await self.session_mgr.update_scores_after_turn(
            student_id=student_id,
            question_length=len(question),
            response_quality=quality,
        )

        return guardrail, final_text, top_book, quality

    async def _replay_cached_turn(self, student_id: str, question: str, language: str, cached: dict) -> None:
        """A cache hit still writes to the student's own history/scores —
        it's a real turn in their session even though nothing was
        regenerated. The cached answer was already faithfulness-checked
        before it was cached, so no guardrail re-check is needed here."""
        await self.session_mgr.save_turn(
            student_id=student_id,
            user_message=question,
            assistant_response=cached["answer"],
            book=cached["book"],
            topic=question[:60],
            sources=cached["sources"],
            language=language,
        )
        await self.session_mgr.update_scores_after_turn(
            student_id=student_id,
            question_length=len(question),
            response_quality=cached["quality"],
        )

    # ── Main (non-streaming) ────────────────────────────────────────────

    async def answer(
        self,
        student_id: str,
        question: str,
        language: str = "auto",
        book_filter: str | None = None,
    ) -> GyanadevaResponse:
        t_total = time.perf_counter()
        resolved_language = self.detector.detect(question) if language == "auto" else language

        # An elliptical follow-up ("what happened next?") means something
        # different at each point in a conversation, so it must never be served
        # from — or written to — a cache keyed on its raw words.
        cacheable = not _looks_like_follow_up(question)
        cache_key = self._cache_key(student_id, question, resolved_language, book_filter)
        cached = self._answer_cache.get(cache_key) if cacheable else None
        if cached is not None:
            await self._replay_cached_turn(student_id, question, resolved_language, cached)
            return GyanadevaResponse(
                answer=cached["answer"],
                sources=cached["sources"],
                language=resolved_language,
                is_grounded=cached["is_grounded"],
                faithfulness=cached["faithfulness"],
                is_out_of_scope=False,
                pronunciation_correction=None,
                latency_ms={"total_ms": (time.perf_counter() - t_total) * 1000, "cache_hit": 1.0},
            )

        setup = await self._prepare_turn(student_id, question, resolved_language, book_filter)
        if setup.out_of_scope:
            return GyanadevaResponse(
                answer=setup.out_of_scope_message,
                sources=[],
                language=setup.language,
                is_grounded=False,
                faithfulness=1.0,
                is_out_of_scope=True,
                pronunciation_correction=None,
                latency_ms={"total_ms": (time.perf_counter() - t_total) * 1000},
            )

        t_generation = time.perf_counter()
        answer_text = await self.guru.generate(
            system_prompt=setup.system_prompt,
            history=setup.history_messages,
            user_question=question,
            language=setup.language,
        )
        generation_ms = (time.perf_counter() - t_generation) * 1000

        guardrail, final_text, top_book, quality = await self._finish_turn(student_id, question, setup, answer_text)
        sources = _unique_citations(setup.top_chunks)
        if cacheable:
            self._answer_cache.set(cache_key, {
            "answer": final_text,
            "sources": sources,
            "book": top_book,
            "is_grounded": guardrail.is_safe,
            "faithfulness": guardrail.faithfulness_score,
            "quality": quality,
        })

        return GyanadevaResponse(
            answer=final_text,
            sources=sources,
            language=setup.language,
            is_grounded=guardrail.is_safe,
            faithfulness=guardrail.faithfulness_score,
            is_out_of_scope=False,
            pronunciation_correction=setup.pronunciation_note,
            latency_ms={
                "total_ms": (time.perf_counter() - t_total) * 1000,
                "retrieval_ms": setup.retrieval_ms,
                "generation_ms": generation_ms,
            },
        )

    # ── Streaming ────────────────────────────────────────────────────────
    # The faithfulness check needs the complete answer, but tokens must
    # reach the child as they're generated for streaming to be worth it.
    # Trade-off taken here: stream tokens live (they can't be un-shown once
    # sent), then run the same faithfulness check used by answer() once the
    # full text is known. If it fails, a corrective follow-up is streamed as
    # one more chunk, and the *fallback* text (not the ungrounded original)
    # is what gets persisted to history/scoring — so a bad turn is corrected
    # for the child and never poisons the next turn's conversation context.

    async def answer_stream(
        self,
        student_id: str,
        question: str,
        language: str = "auto",
        book_filter: str | None = None,
    ):
        resolved_language = self.detector.detect(question) if language == "auto" else language

        # An elliptical follow-up ("what happened next?") means something
        # different at each point in a conversation, so it must never be served
        # from — or written to — a cache keyed on its raw words.
        cacheable = not _looks_like_follow_up(question)
        cache_key = self._cache_key(student_id, question, resolved_language, book_filter)
        cached = self._answer_cache.get(cache_key) if cacheable else None
        if cached is not None:
            yield cached["answer"]
            await self._replay_cached_turn(student_id, question, resolved_language, cached)
            return

        setup = await self._prepare_turn(student_id, question, resolved_language, book_filter)
        if setup.out_of_scope:
            yield setup.out_of_scope_message
            return

        full = ""
        async for piece in self.guru.stream(setup.system_prompt, setup.history_messages, question, setup.language):
            full += piece
            yield piece

        guardrail = self.guardrails.check_faithfulness(
            query=question,
            answer=full,
            context_chunks=_grounding_context(setup.top_chunks),
            language=setup.language,
        )
        final_text = full
        if not guardrail.is_safe and guardrail.safe_fallback:
            final_text = guardrail.safe_fallback
            yield "\n\n" + guardrail.safe_fallback

        top_book = setup.top_chunks[0].book if setup.top_chunks else None
        sources = _unique_citations(setup.top_chunks)
        await self.session_mgr.save_turn(
            student_id=student_id,
            user_message=question,
            assistant_response=final_text,
            book=top_book,
            topic=question[:60],
            sources=sources,
            language=setup.language,
        )
        quality = self.guru.estimate_response_quality(final_text) if guardrail.is_safe else 0.1
        await self.session_mgr.update_scores_after_turn(
            student_id=student_id,
            question_length=len(question),
            response_quality=quality,
        )
        if cacheable:
            self._answer_cache.set(cache_key, {
            "answer": final_text,
            "sources": sources,
            "book": top_book,
            "is_grounded": guardrail.is_safe,
            "faithfulness": guardrail.faithfulness_score,
            "quality": quality,
        })