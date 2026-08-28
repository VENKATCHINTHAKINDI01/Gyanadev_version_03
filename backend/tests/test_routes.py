"""
tests/test_routes.py — Route-level integration tests (TestClient) for the
actual FastAPI app: auth, guru ask/stream, audio, profile/quiz/badges/
summary, health. See tests/conftest.py for the shared fixtures/fakes.

Unlike tests/test_all.py (isolated unit tests with dependencies mocked at
import time), these exercise the real routing + dependency-injection wiring
— this is exactly the layer that had zero coverage before Phase 5 and where
Phase 1's pipeline-bypass bug would have been caught immediately.
"""
from __future__ import annotations

from tests.conftest import auth_headers, make_student


# ══════════════════════════════════════════════════════════════════
# Auth
# ══════════════════════════════════════════════════════════════════

class TestAuthRoutes:
    def test_register_success(self, app_client):
        client, mongo, _ = app_client
        resp = client.post("/auth/register", json={
            "name": "Priya Sharma", "email": "priya@test.com",
            "password": "GoodPassw0rd", "age": 11, "preferred_language": "hi",
        })
        assert resp.status_code == 200
        body = resp.json()
        assert body["access_token"]
        assert body["name"] == "Priya Sharma"
        assert "priya@test.com" in mongo.by_email

    def test_register_duplicate_email_409(self, app_client):
        client, mongo, _ = app_client
        mongo.add_student(make_student(student_id="existing-1", email="dup@test.com"))
        resp = client.post("/auth/register", json={
            "name": "Another Kid", "email": "dup@test.com",
            "password": "GoodPassw0rd", "age": 10,
        })
        assert resp.status_code == 409

    def test_login_success(self, app_client):
        client, mongo, _ = app_client
        mongo.add_student(make_student(student_id="stu-login", email="login@test.com"))
        resp = client.post("/auth/login", json={"email": "login@test.com", "password": "Sup3rSecret!"})
        assert resp.status_code == 200
        assert resp.json()["student_id"] == "stu-login"

    def test_login_wrong_password_401(self, app_client):
        client, mongo, _ = app_client
        mongo.add_student(make_student(student_id="stu-login2", email="login2@test.com"))
        resp = client.post("/auth/login", json={"email": "login2@test.com", "password": "wrong-pass"})
        assert resp.status_code == 401

    def test_login_rate_limit_429(self, app_client):
        client, mongo, _ = app_client
        mongo.add_student(make_student(student_id="stu-login3", email="login3@test.com"))
        body = {"email": "login3@test.com", "password": "wrong-pass"}
        statuses = [client.post("/auth/login", json=body).status_code for _ in range(6)]
        assert statuses[:5] == [401] * 5
        assert statuses[5] == 429


# ══════════════════════════════════════════════════════════════════
# Guru ask / ask-stream — the exact wiring Phase 1 fixed
# ══════════════════════════════════════════════════════════════════

class TestGuruAsk:
    def test_ask_in_scope_runs_full_pipeline(self, app_client):
        client, mongo, pipeline_holder = app_client
        mongo.add_student(make_student(student_id="stu-ask"))
        resp = client.post(
            "/api/v1/guru/ask",
            json={"question": "Who is Arjuna?", "language": "en"},
            headers=auth_headers("stu-ask"),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["is_grounded"] is True
        assert body["sources"] == ["Bhagavad Gita — Chapter 1"]
        assert "retrieval_ms" in body["latency_ms"]
        assert "generation_ms" in body["latency_ms"]

        pipeline = pipeline_holder[0]
        assert pipeline._retriever.calls, "retrieval should have run for an in-scope question"
        assert pipeline._llm.generate_with_history.call_count == 1

        # Scoring + history actually persisted — this is the wiring Phase 1
        # restored (session_mgr.update_scores_after_turn was previously dead).
        student = mongo.students["stu-ask"]
        assert student["scores"]["knowledge"] > 0
        assert student["scores"]["total_interactions"] == 1
        assert len(mongo.history["stu-ask"]) == 2  # user + assistant turn

    def test_ask_out_of_scope_returns_scope_guard_fallback(self, app_client):
        client, mongo, pipeline_holder = app_client
        mongo.add_student(make_student(student_id="stu-oos"))
        resp = client.post(
            "/api/v1/guru/ask",
            json={"question": "What is the capital of France?", "language": "en"},
            headers=auth_headers("stu-oos"),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["is_grounded"] is False
        assert body["sources"] == []
        assert "outside our texts" in body["answer"]

        pipeline = pipeline_holder[0]
        assert pipeline._retriever.calls == [], "scope guard must short-circuit before retrieval"
        assert pipeline._llm.generate_with_history.call_count == 0
        assert "stu-oos" not in mongo.history

    def test_ask_unfaithful_answer_persists_safe_fallback_not_hallucination(self, app_client):
        client, mongo, pipeline_holder = app_client
        mongo.add_student(make_student(student_id="stu-unfaithful"))
        # Fake LLM returns text with ~zero word overlap with the retrieved
        # context — guardrails.check_faithfulness() should fail this.
        hallucination = "Purple spaceships orbited chocolate volcanoes while robots sang opera."
        client.post(
            "/api/v1/guru/ask",
            json={"question": "Who is Arjuna?", "language": "en"},
            headers=auth_headers("stu-unfaithful"),
        )
        pipeline = pipeline_holder[0]
        pipeline._llm.generate_with_history.return_value = hallucination

        resp = client.post(
            "/api/v1/guru/ask",
            json={"question": "Tell me about Arjuna's father", "language": "en"},
            headers=auth_headers("stu-unfaithful"),
        )
        body = resp.json()
        assert body["is_grounded"] is False
        assert hallucination not in body["answer"]

        saved_assistant_turns = [m for m in mongo.history["stu-unfaithful"] if m["role"] == "assistant"]
        assert all(hallucination not in m["content"] for m in saved_assistant_turns)

    def test_ask_cache_hit_skips_regeneration_but_still_saves_turn(self, app_client):
        client, mongo, pipeline_holder = app_client
        mongo.add_student(make_student(student_id="stu-cache"))
        payload = {"question": "Who is Arjuna?", "language": "en"}
        r1 = client.post("/api/v1/guru/ask", json=payload, headers=auth_headers("stu-cache"))
        r2 = client.post("/api/v1/guru/ask", json=payload, headers=auth_headers("stu-cache"))
        assert r1.status_code == r2.status_code == 200
        assert r1.json()["answer"] == r2.json()["answer"]

        pipeline = pipeline_holder[0]
        assert pipeline._llm.generate_with_history.call_count == 1, "second identical ask should be a cache hit"
        assert len(mongo.history["stu-cache"]) == 4, "cache hit still writes its own turn to history"

    def test_ask_question_max_length_422(self, app_client):
        client, mongo, _ = app_client
        mongo.add_student(make_student(student_id="stu-long"))
        resp = client.post(
            "/api/v1/guru/ask",
            json={"question": "a" * 1001, "language": "en"},
            headers=auth_headers("stu-long"),
        )
        assert resp.status_code == 422

    def test_ask_rate_limit_429(self, app_client):
        client, mongo, _ = app_client
        mongo.add_student(make_student(student_id="stu-rate"))
        payload_base = {"language": "en"}
        statuses = []
        for i in range(21):
            resp = client.post(
                "/api/v1/guru/ask",
                json={"question": f"Who is Arjuna? {i}", **payload_base},
                headers=auth_headers("stu-rate"),
            )
            statuses.append(resp.status_code)
        assert statuses[-1] == 429
        assert all(s == 200 for s in statuses[:20])

    def test_ask_stream_basic(self, app_client):
        client, mongo, pipeline_holder = app_client
        mongo.add_student(make_student(student_id="stu-stream"))
        with client.stream(
            "POST", "/api/v1/guru/ask/stream",
            json={"question": "Who is Arjuna?", "language": "en"},
            headers=auth_headers("stu-stream"),
        ) as resp:
            assert resp.status_code == 200
            chunks = [line for line in resp.iter_lines() if line]
        assert any("[DONE]" in c for c in chunks)
        assert len(chunks) > 1
        assert len(mongo.history["stu-stream"]) == 2


# ══════════════════════════════════════════════════════════════════
# Audio
# ══════════════════════════════════════════════════════════════════

class TestAudioRoutes:
    def test_transcribe_success(self, app_client, monkeypatch):
        client, mongo, _ = app_client
        mongo.add_student(make_student(student_id="stu-audio"))

        async def fake_transcribe_async(self, audio_bytes, language=None):
            return "Who is Arjuna?", "en"

        monkeypatch.setattr("multilingual.sarvam.SarvamSTT.transcribe_async", fake_transcribe_async)

        resp = client.post(
            "/api/v1/audio/transcribe",
            files={"audio": ("clip.wav", b"RIFF-fake-wav-bytes", "audio/wav")},
            data={"language": "auto"},
            headers=auth_headers("stu-audio"),
        )
        assert resp.status_code == 200
        assert resp.json() == {"text": "Who is Arjuna?", "detected_language": "en"}

    def test_speak_success(self, app_client, monkeypatch):
        client, mongo, _ = app_client
        mongo.add_student(make_student(student_id="stu-audio2"))

        async def fake_speak_async(self, text, language="en"):
            return b"RIFF-fake-wav-audio-bytes"

        monkeypatch.setattr("multilingual.sarvam.SarvamTTS.speak_async", fake_speak_async)

        resp = client.post(
            "/api/v1/audio/speak",
            data={"text": "Arjuna was brave.", "language": "en"},
            headers=auth_headers("stu-audio2"),
        )
        assert resp.status_code == 200
        assert resp.content == b"RIFF-fake-wav-audio-bytes"
        assert resp.headers["content-type"] == "audio/wav"


# ══════════════════════════════════════════════════════════════════
# Profile / progress / pronunciation / badges / summary
# ══════════════════════════════════════════════════════════════════

class TestProfileRoutes:
    def test_profile_smoke(self, app_client):
        client, mongo, _ = app_client
        mongo.add_student(make_student(student_id="stu-profile"))
        resp = client.get("/api/v1/student/profile", headers=auth_headers("stu-profile"))
        assert resp.status_code == 200
        assert resp.json()["student_id"] == "stu-profile"

    def test_progress_smoke(self, app_client):
        client, mongo, _ = app_client
        mongo.add_student(make_student(student_id="stu-progress"))
        resp = client.get("/api/v1/student/progress", headers=auth_headers("stu-progress"))
        assert resp.status_code == 200
        body = resp.json()
        assert body["teaching_level"] == "beginner"

    def test_pronunciation_history_smoke(self, app_client):
        client, mongo, _ = app_client
        mongo.add_student(make_student(student_id="stu-pron"))
        mongo.pronunciation_log.append({
            "student_id": "stu-pron", "wrong_word": "arjoon", "correct_word": "Arjuna",
        })
        resp = client.get("/api/v1/student/pronunciation", headers=auth_headers("stu-pron"))
        assert resp.status_code == 200
        body = resp.json()
        assert body["common_errors"][0]["correct"] == "Arjuna"
        assert body["total_corrections"] == 1

    def test_badges_reflect_student_scores(self, app_client):
        client, mongo, _ = app_client
        student = make_student(student_id="stu-badges")
        student["scores"]["total_interactions"] = 3
        student["scores"]["knowledge"] = 30
        student["streak"] = 8
        mongo.add_student(student)
        resp = client.get("/api/v1/student/badges", headers=auth_headers("stu-badges"))
        assert resp.status_code == 200
        badges = {b["id"]: b["unlocked"] for b in resp.json()["badges"]}
        assert badges["first_question"] is True
        assert badges["streak_7"] is True
        assert badges["knowledge_25"] is True
        assert badges["knowledge_50"] is False
        assert badges["first_quiz"] is False

    def test_summary_bundles_profile_progress_badges(self, app_client):
        client, mongo, _ = app_client
        mongo.add_student(make_student(student_id="stu-summary"))
        resp = client.get("/api/v1/student/summary", headers=auth_headers("stu-summary"))
        assert resp.status_code == 200
        body = resp.json()
        assert set(body.keys()) == {"profile", "progress", "badges"}
        assert body["profile"]["student_id"] == "stu-summary"


# ══════════════════════════════════════════════════════════════════
# Quiz
# ══════════════════════════════════════════════════════════════════

def _sample_quiz_payloads() -> list[dict]:
    return [
        {
            "clean_text": "Krishna explains the nature of the eternal soul to Arjuna on the battlefield.",
            "text": "Krishna explains the nature of the eternal soul to Arjuna on the battlefield.",
            "section_name": "Sankhya Yoga", "characters": ["Krishna", "Arjuna"],
            "topics": ["moksha"], "source_citation": "Bhagavad Gita — Chapter 2",
        },
        {
            "clean_text": "Krishna teaches Arjuna about selfless action without attachment to results.",
            "text": "Krishna teaches Arjuna about selfless action without attachment to results.",
            "section_name": "Karma Yoga", "characters": ["Krishna"],
            "topics": ["karma"], "source_citation": "Bhagavad Gita — Chapter 3",
        },
        {
            "clean_text": "Arjuna asks Krishna about the path of devotion and loving surrender.",
            "text": "Arjuna asks Krishna about the path of devotion and loving surrender.",
            "section_name": "Bhakti Yoga", "characters": ["Arjuna"],
            "topics": ["devotion"], "source_citation": "Bhagavad Gita — Chapter 12",
        },
        {
            "clean_text": "Krishna reveals his universal form to Arjuna in a vision of wonder.",
            "text": "Krishna reveals his universal form to Arjuna in a vision of wonder.",
            "section_name": "Vishwarupa Darshana Yoga", "characters": ["Krishna", "Arjuna"],
            "topics": ["wisdom"], "source_citation": "Bhagavad Gita — Chapter 11",
        },
        {
            "clean_text": "Krishna describes the qualities of one established in steady wisdom.",
            "text": "Krishna describes the qualities of one established in steady wisdom.",
            "section_name": "Sankhya Yoga", "characters": ["Krishna"],
            "topics": ["dharma"], "source_citation": "Bhagavad Gita — Chapter 2",
        },
    ]


class TestQuizRoutes:
    def test_quiz_generate_and_submit_perfect_round_trip(self, app_client):
        from api.routes.quiz import _quiz_cache

        client, mongo, pipeline_holder = app_client
        mongo.add_student(make_student(student_id="stu-quiz"))
        pipeline_holder[0]._qdrant.sample_chunks.return_value = _sample_quiz_payloads()

        gen_resp = client.get(
            "/api/v1/quiz/bhagavad_gita", params={"count": 2},
            headers=auth_headers("stu-quiz"),
        )
        assert gen_resp.status_code == 200
        quiz = gen_resp.json()
        assert quiz["book"] == "bhagavad_gita"
        assert len(quiz["questions"]) >= 1
        for q in quiz["questions"]:
            assert len(q["options"]) == 4
            assert "_correct_index" not in q

        cached = _quiz_cache.get(quiz["quiz_id"])
        answers = [{"id": qid, "selected_index": idx} for qid, idx in cached["answer_key"].items()]

        submit_resp = client.post(
            "/api/v1/quiz/submit",
            json={"quiz_id": quiz["quiz_id"], "answers": answers},
            headers=auth_headers("stu-quiz"),
        )
        assert submit_resp.status_code == 200
        result = submit_resp.json()
        assert result["score"] == 100.0
        assert result["correct_count"] == result["total_questions"]

        # Quiz-derived badges now reflect the just-recorded attempt.
        badges_resp = client.get("/api/v1/student/badges", headers=auth_headers("stu-quiz"))
        badges = {b["id"]: b["unlocked"] for b in badges_resp.json()["badges"]}
        assert badges["first_quiz"] is True
        assert badges["perfect_quiz"] is True

        # A quiz can't be replayed once submitted.
        replay_resp = client.post(
            "/api/v1/quiz/submit",
            json={"quiz_id": quiz["quiz_id"], "answers": answers},
            headers=auth_headers("stu-quiz"),
        )
        assert replay_resp.status_code == 404

    def test_quiz_not_enough_verses_404(self, app_client):
        client, mongo, pipeline_holder = app_client
        mongo.add_student(make_student(student_id="stu-quiz2"))
        pipeline_holder[0]._qdrant.sample_chunks.return_value = []
        resp = client.get("/api/v1/quiz/bhagavad_gita", headers=auth_headers("stu-quiz2"))
        assert resp.status_code == 404


# ══════════════════════════════════════════════════════════════════
# Health
# ══════════════════════════════════════════════════════════════════

class TestHealthRoutes:
    def test_health_root_ok(self, app_client):
        client, _, _ = app_client
        resp = client.get("/")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    def test_ready_when_healthy(self, app_client):
        client, mongo, pipeline_holder = app_client
        resp = client.get("/ready")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ready"
        assert body["checks"]["qdrant"].startswith("ok")
        assert body["checks"]["mongodb"] == "ok"

    def test_ready_degraded_sanitizes_errors(self, app_client):
        client, mongo, pipeline_holder = app_client
        secret_detail = "connection refused to internal-mongo-host.private:27017 user=admin"
        pipeline_holder[0]._qdrant.get_stats.side_effect = RuntimeError(secret_detail)
        # /ready pings through client.admin.command, not db.command
        mongo.client.admin.command.side_effect = RuntimeError(secret_detail)

        resp = client.get("/ready")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "degraded"
        assert body["checks"]["qdrant"] == "error"
        assert body["checks"]["mongodb"] == "error"
        assert secret_detail not in resp.text
        assert "internal-mongo-host" not in resp.text
