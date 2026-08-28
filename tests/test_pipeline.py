"""
tests/test_pipeline.py — Direct unit tests for
rag/pipeline.py::GyanadevaRAGPipeline internals (_prepare_turn/_finish_turn/
answer/answer_stream): scope-guard short-circuit, faithfulness pass/fail
branching, cache hit/miss. Complements tests/test_routes.py's end-to-end
coverage of the same wiring through the actual HTTP routes — kept here too
since these exercise the pipeline class directly, without needing a full
TestClient/app around it.
"""
from __future__ import annotations

import pytest

from api.config import get_settings
from tests.conftest import FakeMongo, build_test_pipeline, make_student


@pytest.fixture
def mongo():
    m = FakeMongo()
    m.add_student(make_student(student_id="stu-1"))
    return m


@pytest.fixture
def pipeline(mongo):
    return build_test_pipeline(get_settings(), mongo)


class TestPrepareTurn:
    async def test_out_of_scope_short_circuits_before_retrieval_or_mongo(self, pipeline, mongo):
        setup = await pipeline._prepare_turn(
            student_id="stu-1", question="What is the capital of France?",
            language="en", book_filter=None,
        )
        assert setup.out_of_scope is True
        assert setup.out_of_scope_message
        assert pipeline._retriever.calls == []
        assert mongo.history == {}

    async def test_in_scope_builds_system_prompt_from_retrieved_context(self, pipeline):
        setup = await pipeline._prepare_turn(
            student_id="stu-1", question="Who is Arjuna?",
            language="en", book_filter=None,
        )
        assert setup.out_of_scope is False
        assert setup.top_chunks
        assert "CONTEXT PASSAGES" in setup.system_prompt
        assert setup.top_chunks[0].text in setup.system_prompt
        assert setup.retrieval_ms >= 0.0
        assert pipeline._retriever.calls[-1]["query"] == "Who is Arjuna?"


class TestFinishTurn:
    async def test_faithful_answer_persists_as_is_and_updates_scores(self, pipeline, mongo):
        setup = await pipeline._prepare_turn("stu-1", "Who is Arjuna?", "en", None)
        grounded_answer = "Arjuna was the third Pandava, a great warrior known for his skill with the bow."
        guardrail, final_text, top_book, quality = await pipeline._finish_turn(
            "stu-1", "Who is Arjuna?", setup, grounded_answer,
        )
        assert guardrail.is_safe is True
        assert final_text == grounded_answer
        assert mongo.students["stu-1"]["scores"]["knowledge"] > 0
        assistant_turns = [m for m in mongo.history["stu-1"] if m["role"] == "assistant"]
        assert assistant_turns[-1]["content"] == grounded_answer

    async def test_unfaithful_answer_persists_safe_fallback_not_the_hallucination(self, pipeline, mongo):
        setup = await pipeline._prepare_turn("stu-1", "Who is Arjuna?", "en", None)
        hallucination = "Purple spaceships orbited chocolate volcanoes while robots sang opera."
        guardrail, final_text, top_book, quality = await pipeline._finish_turn(
            "stu-1", "Who is Arjuna?", setup, hallucination,
        )
        assert guardrail.is_safe is False
        assert final_text != hallucination
        assistant_turns = [m for m in mongo.history["stu-1"] if m["role"] == "assistant"]
        assert assistant_turns[-1]["content"] == final_text
        assert hallucination not in assistant_turns[-1]["content"]
        # An unsafe/ungrounded turn should score as low quality, not reward it.
        assert quality == 0.1


class TestAnswerCaching:
    async def test_cache_miss_then_hit_skips_second_generation(self, pipeline, mongo):
        r1 = await pipeline.answer(student_id="stu-1", question="Who is Arjuna?", language="en")
        r2 = await pipeline.answer(student_id="stu-1", question="Who is Arjuna?", language="en")

        assert r1.answer == r2.answer
        assert pipeline._llm.generate_with_history.call_count == 1
        assert r2.latency_ms.get("cache_hit") == 1.0
        # Cache hit still writes its own turn — see _replay_cached_turn's docstring.
        assert len(mongo.history["stu-1"]) == 4

    async def test_cache_key_is_scoped_per_student(self, mongo):
        mongo.add_student(make_student(student_id="stu-2", email="other@test.com"))
        pipeline = build_test_pipeline(get_settings(), mongo)
        await pipeline.answer(student_id="stu-1", question="Who is Arjuna?", language="en")
        await pipeline.answer(student_id="stu-2", question="Who is Arjuna?", language="en")
        assert pipeline._llm.generate_with_history.call_count == 2, (
            "identical questions from different students must not share a cache entry "
            "(the system prompt is personalized per student)"
        )


class TestAnswerStream:
    async def test_stream_yields_chunks_and_saves_full_turn(self, pipeline, mongo):
        chunks = [c async for c in pipeline.answer_stream(
            student_id="stu-1", question="Who is Arjuna?", language="en",
        )]
        assert len(chunks) >= 1
        assert len(mongo.history["stu-1"]) == 2

    async def test_stream_out_of_scope_yields_single_fallback_and_saves_nothing(self, pipeline, mongo):
        chunks = [c async for c in pipeline.answer_stream(
            student_id="stu-1", question="What is the capital of France?", language="en",
        )]
        assert len(chunks) == 1
        assert "outside our texts" in chunks[0]
        assert mongo.history == {}

    async def test_stream_appends_safe_fallback_when_unfaithful(self, pipeline, mongo):
        pipeline._llm.stream_chunks = ["Purple ", "spaceships ", "orbited ", "chocolate ", "volcanoes."]
        chunks = [c async for c in pipeline.answer_stream(
            student_id="stu-1", question="Who is Arjuna?", language="en",
        )]
        full_streamed = "".join(chunks)
        assert "I could not find the answer" in full_streamed
        assistant_turns = [m for m in mongo.history["stu-1"] if m["role"] == "assistant"]
        assert "spaceships" not in assistant_turns[-1]["content"]
