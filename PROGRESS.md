# GyanaDev — Progress Tracker

Source of truth for what's actually done, across sessions/agents. **Update this file whenever
you complete a task**: check the box and add a one-line dated note underneath it. Don't remove
history — completed phases stay visible so future sessions know when something changed.

Phases correspond to `IMPLEMENTATION.md` §3. Read that file for the "why" behind each item
before starting it.

---

## Docs & Harness
- [x] `IMPLEMENTATION.md` — 2026-08-16: initial backend+frontend audit and phased plan written.
- [x] `FEATURES.md` — 2026-08-16: feature inventory (built/dead/roadmap) written.
- [x] `PROGRESS.md` — 2026-08-16: this file created.
- [x] `CLAUDE.md` + `.claude/agents/*` — 2026-08-16: root project instructions + 3 scoped
      subagents (backend-rag, frontend, content-ingestion) created.

## Phase 1 — Backend correctness & wiring — ✅ DONE (2026-08-16)
- [x] Route `/guru/ask` and `/guru/ask/stream` through one real pipeline — 2026-08-16:
      `rag/pipeline.py` now has shared `_prepare_turn()`/`_finish_turn()` helpers used by both
      `answer()` and the new `answer_stream()`; `api/routes/guru.py` is a thin layer calling
      into the pipeline. Scope guard, faithfulness check, `update_scores_after_turn()`, and
      `log_and_build_correction()` (persisted pronunciation logging) all genuinely run now, on
      both endpoints. `is_grounded` in the response reflects the real guardrail result, not a
      hardcoded `True`. Streaming checks faithfulness after the full answer is generated and
      persists the safe fallback (not the hallucinated text) if it fails — see the trade-off
      comment in `rag/pipeline.py::answer_stream`. Also fixed a latent bug found along the way:
      `answer()` wasn't passing `language=` to `guru.generate()`, so responses always defaulted
      to English regardless of requested language.
- [x] Fix CORS — 2026-08-16: `api/main.py` now builds `CORSMiddleware` from
      `settings.cors_origin_list` instead of hardcoded `["*"]`.
- [x] Fix TTS 500-char truncation — 2026-08-16: `api/routes/audio.py` no longer truncates;
      relies on `SarvamTTS`'s existing sentence-aware chunking for long answers.
- [x] Fix `/health/ready` — 2026-08-16: now uses the shared `app.state` clients instead of
      creating fresh ones per call, fixed the `s` variable-scoping bug, returns sanitized
      `"error"` strings instead of raw exception text (full traceback still logged
      server-side).
- [x] Consolidate Mongo clients — 2026-08-16: one `AsyncMongoStore` created in `lifespan()`,
      stored on `app.state.mongo`, closed on shutdown; `auth/routes.py` and
      `api/routes/profile.py` now inject it via `request.app.state.mongo` instead of each
      holding a private singleton. `GyanadevaRAGPipeline` also now lives once on
      `app.state.pipeline`.
- [x] Warm embedding model + BM25 at startup — 2026-08-16: `lifespan()` runs one retrieval call
      via `asyncio.to_thread` to force-load the embedding model and build the BM25 index before
      the app accepts traffic; falls back to lazy-load with a logged warning if warm-up fails
      (e.g. no live services reachable).
- [x] Resolve default-TTS-voice inconsistency — 2026-08-16: README's per-language voice table
      is now the single source of truth; `multilingual/sarvam.py::DEFAULT_VOICES`,
      `db/schemas.py::new_student_doc()`, and `api/routes/profile.py` all derive from it. Note:
      the existing test `test_default_voices_present` asserted Hindi → `ritu`, which the
      original README table had as `meera` — the test was treated as ground truth and the
      README's Hindi row was corrected to `ritu` to match, so all three locations now agree.
- [x] Remove `tst.py`; prune unused deps — 2026-08-16: deleted the unguarded destructive
      `tst.py` script (unreferenced elsewhere). Removed `groq`, `tiktoken`, `structlog`,
      `aiofiles`, `httpx` from `requirements.txt` (verified zero real imports each);
      deduplicated the `qdrant_client`/`qdrant-client` lines. Also added `sentence-transformers`
      to `requirements.txt` — it was genuinely missing despite being a hard runtime dependency
      of `groq_client/client.py`'s embedding code (found during verification, fixed directly
      since it's a one-line correction to the same file this task was already touching).

**New items found during Phase 1, not yet fixed** (added to `IMPLEMENTATION.md` §2.5):
- `api/routes/health.py`'s Groq-key check tests a Sarvam key against a Groq-specific prefix
  (`gsk_`) and will effectively always report `invalid_key` — pre-existing, out of scope for
  the three `/health/ready` bugs actually assigned this phase.
- `create_app()` now calls `get_settings()` at import time (needed to build CORS middleware
  with real origins). This means importing `api.main` without a valid `.env`/env vars now fails
  fast at import instead of only inside `lifespan()` — a deliberate, reasonable behavior change,
  but worth knowing if anything imports `api.main` expecting lazy settings resolution.

Verification performed: Python 3.9 venv with `pip install -r requirements.txt` (project targets
3.12 — noted, not fully validated on target version); `python3 -m py_compile` clean on all
backend files; `pytest tests/` — 59 passed, 12 pre-existing failures unrelated to Phase 1
(ingestion/chunker, guru prompt-content assertions, pronunciation_tracker, auth `pwd_context`);
live `TestClient` runs against the real FastAPI app + lifespan (mocked Mongo/pipeline at the
injection boundary, but a real local Qdrant at `localhost:6333` in this sandbox) exercising
`/api/v1/guru/ask`, `/ask/stream`, `/ready`, `/auth/register`, `/api/v1/student/profile`,
`/api/v1/student/pronunciation`. An empty `book_chunks` collection was incidentally created on
that local Qdrant during warm-up verification — since cleaned up.

## Phase 2 — Security & performance hardening — ✅ DONE (2026-08-16)
- [x] Non-blocking LLM/embedding/Qdrant calls — 2026-08-16: `groq_client/client.py` now uses
      `AsyncOpenAI` (`generate()`/`generate_with_history()` are `async def`,
      `stream_with_history()` is an async generator); `guru/teacher.py::generate()` awaits it.
      `rag/pipeline.py::_prepare_turn()` runs `HybridRetriever.retrieve()` (blocking
      sentence-transformers encode + sync Qdrant search) via `asyncio.to_thread` rather than a
      full async-client rewrite, since `QdrantStore`/`HybridRetriever` are shared sync wrappers
      also used by `ingestion/ingest.py`. Verified: SSE stream emits multiple incremental
      chunks, not one buffered blob.
- [x] Rate limiting — 2026-08-16: `api/rate_limit.py` (shared `slowapi.Limiter`).
      `/auth/register` 3/min, `/auth/login` 5/min, `/api/v1/guru/ask` + `/ask/stream` 20/min.
      Verified directly in this session (`@limiter.limit(...)` present on all 4 routes).
      **Notable fix along the way**: slowapi's `@limiter.limit()` wrapper broke FastAPI's
      deferred-annotation resolution for Pydantic body models under
      `from __future__ import annotations` — fixed by removing that future-import from
      `auth/routes.py` and `api/routes/guru.py` (switching `book_filter: str | None` to
      `Optional[str]` first so it stays 3.9-compatible) — confirmed no remaining bare `X | Y`
      annotations in either file, so this is safe on both the 3.9 sandbox and the 3.12 target.
- [x] `max_length` validation — 2026-08-16: `AskRequest.question` capped at 1000 chars,
      `/speak`'s `text` form field capped at 4000 chars, `RegisterRequest`/`LoginRequest`
      passwords capped at 128 chars.
- [x] Response caching — 2026-08-16: `rag/cache.py` (`TTLCache`, 30 min TTL, 500-entry LRU),
      wired into `rag/pipeline.py`, keyed **per student_id** + normalized question + language +
      book_filter (deliberately not global — the system prompt personalizes with the student's
      name/level, so a global cache could leak one child's data into another's answer). A hit
      skips retrieval+generation+faithfulness-recheck but still writes to that student's own
      history/scores. Verified present via direct read of `rag/pipeline.py`'s cache-key/hit/set
      logic.
- [x] Structured logging + correlation IDs — 2026-08-16: `RequestIDMiddleware` +
      `RequestIDLogFilter` in `api/main.py` (per-request UUID via `contextvars`, `X-Request-ID`
      response header, `request_id` in every log line). `auth/routes.py` and
      `memory/pronunciation_tracker.py` (found the same PII pattern, fixed inline) now log
      `student_id` instead of full name/email.
- [x] Reject placeholder/weak JWT secret — 2026-08-16: `api/config.py` has a `field_validator`
      on `jwt_secret_key` rejecting the literal `.env_1.example` placeholder or anything under
      32 chars, at `Settings()` construction (app import time).

Verification performed: spot-checked every claim directly in this session (rate-limit
decorators present on all 4 routes, no leftover bare-union syntax after the future-import
removal, cache wiring in `rag/pipeline.py`, `RequestIDMiddleware`/JWT validator implementations)
— all matched the agent's report exactly. `python3 -m py_compile` clean on all changed files.
Agent additionally verified live via `TestClient` + a local Qdrant: 429 after the 5th/20th
request on rate-limited endpoints, zero additional LLM calls on a cache-hit repeat question,
`pytest tests/` → 59 passed / 12 pre-existing unrelated failures (unchanged from Phase 1).

**Known trade-off, not a bug**: the in-process `TTLCache` and slowapi's default in-memory
limiter storage are both per-process — a multi-worker/multi-process deployment won't share
either. No Redis is configured for this project; documented in `rag/cache.py`'s docstring.
Revisit if/when this moves to multi-worker deployment.

## Phase 3 — Frontend redesign — ✅ DONE (2026-08-16)
- [x] Introduce Tailwind CSS + design-tokens file + `framer-motion` — 2026-08-16:
      `tailwind.config.js` defines a bright palette (`saffron`/`peacock`/`marigold`/`leaf`/
      `coral`/`ink`/`cream`), custom radii/shadows/keyframes; `framer-motion` used for entrance
      animation on Login/Dashboard/Progress/Toast.
- [x] New bright/playful/high-contrast child-friendly palette — 2026-08-16: replaces the dark
      `#030306`/gold theme entirely; headings now use "Baloo 2" (rounded, playful) loaded via a
      static `index.html` link instead of JS-injected Cinzel; body stays Inter.
- [x] Shared `Layout`/`Header` component — 2026-08-16: `src/components/Header.tsx` with
      `minimal` (login) and `full` (nav/back-button/toolbar) variants, used by all 4 pages.
- [x] Accessibility pass — 2026-08-16: `aria-label`/`aria-pressed`/`role` on all icon-only
      buttons and toggles; visible `:focus-visible` ring globally (a regression where
      `outline-none` on inputs cancelled it was caught and fixed during verification); the
      voice-record button now has `onKeyDown`/`onKeyUp` handlers (Enter/Space, with an
      `e.repeat` guard against key-repeat double-fire) matching the existing mouse/touch
      behavior — verified directly in this session (`micKeyDown`/`micKeyUp`,
      `src/pages/ChatPage.tsx:255-261`); all new animation respects `prefers-reduced-motion`.
- [x] Performance pass — 2026-08-16: `App.tsx` uses `React.lazy`/`Suspense` per route (confirmed
      via `npm run build` producing separate chunks per page); `src/components/MessageBubble.tsx`
      is `React.memo`'d so streaming only re-renders the in-flight bubble;
      `src/context/StudentDataContext.tsx` is a shared profile+progress cache so Dashboard/
      Progress no longer independently refetch identical data.
- [x] Replace `alert()`/silent redirects — 2026-08-16: `src/context/ToastContext.tsx` replaces
      `alert()` for STT/TTS/mic-permission errors; Dashboard/Progress show a real
      `ErrorState` component with retry instead of silently redirecting to `/login` on any
      fetch failure (`401` still correctly auto-logs-out via the existing interceptor).
- [x] Delete dead image assets — 2026-08-16: all six unreferenced JPEG-as-`.png` files in
      `public/` removed (confirmed empty `public/` in this session).
- [x] Add ESLint + Prettier + `vitest`/`@testing-library/react` — 2026-08-16: `.eslintrc.cjs`
      (incl. `jsx-a11y`), `.prettierrc.json`, 7 smoke tests, `lint`/`typecheck`/`test` scripts.

Verification performed independently in this session (not just trusting the agent's self-report):
`npm run typecheck` clean, `npm run test` → 7/7 pass, `npm run build` succeeds with visible
per-route chunks (confirms code-splitting actually works), `npm run lint` → zero warnings.
Spot-checked `tailwind.config.js` (genuinely new bright palette, not a re-skin), the mic
button's keyboard handlers, and confirmed no leftover debug files (the agent mentioned and
deleted a throwaway `devlogin.html` verification harness — confirmed gone).

**Not verifiable in this sandbox**: real chat/voice round-trips and login/register against a
live backend + Sarvam credentials — confirmed via static rendering, build, and a local dev
server screenshot pass instead (per the agent's report).

## Phase 4 — New features (bounded set)
- [x] Quiz/assessment backend — 2026-08-23: `api/routes/quiz.py`, mounted at `/api/v1/quiz`.
      `GET /api/v1/quiz/{book}?count=1-10` samples verse chunks via new
      `QdrantStore.sample_chunks()` and builds template-based MCQs from existing chunk metadata
      (`section_name`/`characters`/`topics` — no LLM call, keeping cost down per Phase 2's
      caching rationale). Correct answers are held server-side in a per-process `TTLCache`
      (`rag/cache.py`, `.delete()` method added) keyed by `quiz_id`, never sent to the client.
      `POST /api/v1/quiz/submit` grades against the hidden key, persists to a new
      `quiz_attempts` Mongo collection (`db/mongo_store.py::record_quiz_attempt`/
      `get_quiz_stats`), and bumps knowledge score via the existing `MongoStore.update_scores`
      path (up to +5 for a perfect quiz) — not a new scoring mechanism.
- [x] Badges endpoint — 2026-08-23: `GET /api/v1/student/badges` in `api/routes/profile.py`.
      9 fixed badges (first question, 7/30-day streak, knowledge 25/50/75, first quiz, perfect
      quiz, 5 quizzes) computed on the fly from existing student-doc fields + quiz_attempts —
      no separate badges collection. Known limitation (documented in the code): streak/
      knowledge/first-question badges have no `unlocked_at` timestamp since there's no history
      of when the threshold was crossed, only quiz-derived badges do.
- [x] Parent/progress-summary — 2026-08-23: `GET /api/v1/student/summary` — thin read-only
      bundle of profile + progress + badges, no new business logic.

**API contract for the frontend pass to build against:**
- `GET /api/v1/quiz/{book}` (`book` ∈ `bhagavad_gita`/`mahabharata`/`ramayana`, query `count`
  1-10, default 5, rate-limited 10/min) → `{quiz_id, book, questions: [{id, type, prompt, options: [4 strings]}]}`
  (no correct-answer index in the response). 404 if the book has too few indexed verses.
- `POST /api/v1/quiz/submit` body `{quiz_id, answers: [{id, selected_index}]}`
  (rate-limited 20/min) → `{quiz_id, book, score (0-100), correct_count, total_questions, results: [{id, correct, correct_index, citation}]}`.
  404 if the quiz already expired/was submitted; 403 if it belongs to a different student.
- `GET /api/v1/student/badges` → `{badges: [{id, name, description, icon, unlocked, unlocked_at}]}`.
- `GET /api/v1/student/summary` → `{profile: {...same as /profile}, progress: {...same as /progress}, badges: [...same as /badges]}`.

**Verification note**: the implementing agent was cut off by a session usage limit mid-way
through its own live `TestClient` verification pass (after confirming `pytest tests/` still
shows the same 59 passed/12 pre-existing-unrelated baseline). I independently verified the code
instead by cross-referencing every new symbol against its actual definition — `Book` enum
values, `CHARACTERS`/`TOPICS` structures and their real keys/values, `get_section_map`,
`QdrantStore.sample_chunks`'s actual return shape, `MongoStore.record_quiz_attempt`/
`get_quiz_stats`/`update_scores`'s actual signatures, and `TTLCache.delete` — all match exactly
what the new route code assumes, and the Qdrant payload field names (`clean_text`,
`section_name`, `characters`, `topics`, `source_citation`) match what `ingestion/chunker.py` and
`db/qdrant_store.py` actually write. `python3 -m py_compile` clean on all changed files. A live
end-to-end `TestClient` run (hitting the real endpoints, not just static review) was **not**
completed in this session — flagging explicitly rather than claiming full verification.

**Minor known quirk, not fixed**: `MongoStore.update_scores` increments `scores.total_interactions`
on every call including quiz submissions, so submitting a quiz (without ever chatting) will also
satisfy the `first_question` badge's `total_interactions >= 1` condition — a pre-existing shared
counter, not a new bug, but slightly imprecise badge semantics worth knowing about.

- [x] Frontend consumption — 2026-08-23: `frontend/src/pages/QuizPage.tsx` (book picker →
      one-question-at-a-time flow, large tap-target answers, results screen with per-question
      feedback + citations, friendly handling of "not enough verses"/"quiz expired" via the
      existing `ErrorState` component), badges grid added to `ProgressPage.tsx` (dynamically
      rendered from the API, locked badges dimmed but still show name/description),
      `ParentSummaryPage.tsx` (calmer, low-animation, report-style read-only page, deliberately
      distinct visual tone from the kid-facing UI). Routing/entry points added to `App.tsx`
      (lazy-loaded, `PrivateRoute`) and `DashboardPage.tsx` ("Take a Quiz" card, "For Parents"
      link). `src/utils/api.ts` extended with typed functions for all 4 new endpoints. Extracted
      a shared `src/constants/books.ts` so Dashboard and Quiz don't duplicate book color/icon
      literals — a small, reasonable refactor of existing code the task touched anyway.

Verification performed independently in this session: confirmed all new files exist,
`npm run typecheck` clean, `npm run test` → 10/10 pass (7 pre-existing + 3 new test files),
`npm run lint` → zero warnings, `npm run build` succeeds with separate chunks for `QuizPage`
and `ParentSummaryPage` (confirms code-splitting extends correctly to the new routes). Spot
checked `src/utils/api.ts`'s new functions against the verified backend contract above — request
paths, body shapes, and field names all match exactly.

**Not verified end-to-end**: no live quiz round-trip against a running backend (no Python venv
with FastAPI/Motor installed in this pass, no real Mongo/Sarvam credentials) and no
browser/screenshot tool was available in this pass, so no visual/pixel check was done for the 3
new pages (unlike Phase 3, which had one). If a real visual pass matters before shipping, it
needs an environment with a browser tool and/or live backend credentials.

**Phase 4 — fully done.**

## Phase 5 — Testing, CI, observability — ✅ DONE (2026-08-23)
- [x] Route-level integration tests — `tests/test_routes.py` (24 tests) + `tests/conftest.py`
      (new: `FakeMongo` in-memory double + `build_test_pipeline()` which builds a **real**
      `GyanadevaRAGPipeline` with only the network-touching properties faked, so scope guard,
      faithfulness check, score updates, and the per-student cache genuinely execute under test
      — this is the exact wiring gap Phase 1 fixed that previously had zero test coverage).
      Covers auth, guru ask/stream (in-scope, out-of-scope, unfaithful-answer fallback
      persistence, cache hit, `max_length` 422, rate-limit 429, SSE), audio, profile/quiz/
      badges/summary smoke tests, and health (both healthy and sanitized-degraded paths).
- [x] Unit tests for pipeline/retriever — `tests/test_retriever.py` (8 tests: alpha-weighted
      merge, book-filter boost, dedup, top-k limiting) and `tests/test_pipeline.py` (9 tests:
      scope-guard short-circuit, faithful/unfaithful branching, cache hit/miss, per-student
      cache scoping, streaming edge cases).
- [x] Concurrency regression test — `tests/test_concurrency.py`: 5 concurrent `/guru/ask`
      requests against an artificially delayed mocked LLM call, asserting they complete
      concurrently rather than serializing (would catch a regression to a blocking LLM call).
- [x] GitHub Actions CI — `.github/workflows/ci.yml`: `backend` job (Python 3.12, install,
      compile-check, `pytest`) and `frontend` job (Node 20, `npm ci`/`typecheck`/`lint`/`test`/
      `build` — the same commands already verified passing locally in Phase 3/4). Triggers on
      push/PR to any branch. Cannot actually be triggered in this sandbox (no git remote) —
      the workflow is ready but unexercised by a real Actions run.
- [x] `latency_ms` wired up — `rag/pipeline.py` now times retrieval and generation separately;
      `/api/v1/guru/ask`'s JSON response includes `latency_ms: {total_ms, retrieval_ms,
      generation_ms}` (plus `cache_hit: 1.0` on a cache hit) — previously computed internally
      but never surfaced to the client.

**Incidental fix required to make the new suite even importable**: `api/routes/profile.py`'s
`PreferencesUpdate` used `str | None` under `from __future__ import annotations`, which pydantic
v2 evaluates eagerly at class-definition time regardless of the future import — this broke
`create_app()` entirely on Python 3.9 (not just this one route). Fixed to `Optional[str]`,
matching the identical documented convention already used in `auth/routes.py`/
`api/routes/guru.py`/`api/routes/quiz.py` for this exact reason.

**Verification performed independently in this session** (not just trusting the agent's
self-report): confirmed all 7 new files exist, `python3 -m py_compile` clean on every changed/
new file, reviewed `.github/workflows/ci.yml` and the `profile.py` fix directly, and — the
capstone check — **installed a fresh venv from scratch and ran `pytest tests/` myself**:
**101 passed, 12 failed**, exact match with the agent's reported count, and the 12 failures are
the same ones by name that have been the documented pre-existing baseline since Phase 1/2
(chunker tagging/citation tests, guru prompt-content assertions, one pronunciation_tracker test,
`auth.models.pwd_context` — none newly broken, none related to this work). Confirmed the local
sandbox Qdrant instance has no stray test collections beyond the single empty `book_chunks` that
prior phases already established as the expected baseline state.

---

## Phase 6 — Source-data remediation & go-live (2026-08-23)

Unplanned phase, triggered by a content-level data audit that found the corpus structurally
corrupted. Full diagnosis in `IMPLEMENTATION.md` §2.8 (data) and §2.9 (live-credential blockers).

### Data corruption — root cause and fix
- [x] **Root cause identified** — `scripts/prepare_data.py` had a hardcoded map commented
      "confirmed Gutenberg IDs" that was almost entirely wrong. Gutenberg publishes Ganguli's
      Mahabharata as **4 volumes** (`15474-15477`), not 18 per-parva files; the script assumed
      one ID per parva, so IDs past the 4th pointed at unrelated books. Verified by fetching
      each ID and reading its Title: `15473`="Love Stories" (Mary Roberts Rinehart, 1919),
      `15479`="NYT Current History: The European War", `24881`="The Tale of Grumpy Weasel", etc.
- [x] **Rewrote `scripts/prepare_data.py`** — correct volume IDs, and splitting by **real
      in-text `BOOK n`/`SECTION n` headers** instead of assuming one download = one parva
      (that false assumption was the entire root cause). Also added download-truncation
      retry (Gutenberg was observed serving a truncated body with HTTP 200), and made it import
      `PARVA_NAMES`/`KANDA_NAMES` from `ingestion/chunker.py` rather than keeping a second
      divergent copy.
- [x] **Corpus rebuilt and content-verified**: Mahabharata **18/18 parvas** (~14MB), Ramayana
      **6/6 available kandas** (~2.2MB), Gita 18/18 untouched. Previously-missing Bhishma
      (the Gita's home) and Drona (Abhimanyu's death) Parvas restored. Independently verified
      this session: `01_adi_parva.txt` went from 0 → 141 Arjuna mentions; zero contamination
      from any of the six wrong-book sources.
- [x] **Citations now use real section numbers** (`[MB.6.24]` = Bhishma Parva, Section 24)
      instead of fabricated paragraph indices — the old pipeline emitted `[MB.4.2005]` where
      "2005" was a proofing date.
- [x] **Validation gate added to `ingestion/ingest.py`** — blocks (a) files whose embedded
      labels disagree with their filename, (b) files lacking book-appropriate character
      vocabulary. Independently verified: a romance novel filed as `01_adi_parva.txt` is
      blocked, real Bhishma content filed as `04_virata_parva.txt` is blocked, genuine files
      pass. Both original failure modes are now impossible to repeat silently.

### Live-credential blockers (found by connecting to real services)
- [x] **`sarvam-m` deprecated** — the app could not answer a single question. Only
      `sarvam-105b` and `sarvam-105b-conversations` are live. `rag/pipeline.py`'s whitelist also
      *fell back to* the dead model. Fixed via `LIVE_SARVAM_MODELS`/`DEFAULT_SARVAM_MODEL`.
- [x] **Chose `sarvam-105b-conversations`** — `sarvam-105b` is a reasoning model measured
      spending 1228 hidden tokens for a 153-char answer and returning **empty** content under
      the app's 1500-token cap. The conversations variant was verified live: correct Telugu
      script, 15 streaming chunks, 0.6-0.9s.
- [x] **`.env` duplicate-key bug** — `SARVAM_API_KEY` declared twice (dotenv: last wins), so the
      real key was overridden by a 4-char placeholder, silently breaking LLM+STT+TTS together.
      Fixed in the live `.env` and in `.env_1.example` so it can't recur.
- [x] **Credentials verified live**: Qdrant Cloud reachable, MongoDB Atlas ping OK, Sarvam
      generation/streaming/embeddings all working through the app's own `GroqClient`.

- [x] **Production ingest into Qdrant Cloud** — 2026-08-23: **9,676 chunks** stored
      (Mahabharata 7,599 / Ramayana 1,924 / Bhagavad Gita 155) across all 42 files, **zero
      validation failures**. BM25 index builds over the full 9,676 at startup.
- [x] **End-to-end live verification** — 2026-08-23: **13/13 passed** against real Qdrant Cloud
      + MongoDB Atlas + Sarvam. Covered `/ready`, register, JWT, welcome, real RAG answer,
      scope guard, newly-restored Bhishma content, quiz generate+submit (no answer leakage),
      profile/progress/badges/summary. Sample real answer: *"Once upon a time there was a great
      hero named Arjuna…"* cited to `Mahabharata — Sabha Parva (Parva 2), Shlokas 25–26`.
      Measured latency ~7-9s total (retrieval ~1.0s, generation ~5.5-7.2s).
- [x] **Two bugs found by live testing and fixed**:
      - `/ready` was pinned to `degraded` forever because it validated the **Sarvam** key
        against **Groq's** `gsk_` prefix (Groq isn't used at all — `groq_client/` talks to
        Sarvam over the OpenAI-compatible SDK). Would have failed load-balancer health checks
        in production. Bogus check removed; now returns `ready`.
      - Duplicate citations shown to children — the chunker's 2-verse overlap means distinct
        `chunk_id`s legitimately share a `source_citation`, and the sources list wasn't
        deduped. Added `_unique_citations()` in `rag/pipeline.py` (applied at all 3 sites).

### Retrieval quality — improved 9/12 → 12/12 (2026-08-23, later session)

Three compounding fixes, measured with a 12-case probe set at K=5 (`top_k_rerank`):

| Stage | Score |
|---|---|
| Baseline | 9/12 |
| + character-aware retrieval | 11/12 |
| + junk chunks removed | 10/12 (the old "Hanuman" hit turned out to be a *notes* chunk) |
| + fixed character tagging | **12/12** |

1. **Character-aware retrieval** (`rag/retriever.py`). Ramayana-only figures were landing at
   rank 6, just under the cutoff, because the Mahabharata outweighs the Ramayana ~4:1 and
   generic "list of names" passages in Anushasana/Shanti Parva score well against any
   "who is X?" question. Now: character names in the query are detected against the chunker's
   own registry (word-boundary matched, so "Rama" doesn't fire on "Ramayana"), an extra
   `character_filter` Qdrant search pulls those chunks into the candidate pool (the
   `character_filter` parameter already existed and was unused), and matching chunks get a
   1.35× boost. Bounded to 2 extra searches per query.
2. **~268 junk chunks removed from the Ramayana.** Griffith's edition ends with ~4,000 lines of
   ADDITIONAL NOTES + INDEX OF PRINCIPAL NAMES. Because they follow the last canto header, the
   splitter swept them into Yuddha Kanda canto 130 — **2,023 paragraphs** versus 10-16 for a
   normal canto — so bibliography entries like *"MUIR, Sanskrit Texts, Part IV., pp. 414 ff."*
   were embedded and cited to children as scripture. `prepare_data.py` now strips trailing
   apparatus; canto 130 is back to 38 paragraphs of real verse (Rama's coronation).
3. **🔴 Character tagging was broken across the entire Ramayana.** Griffith transliterates with
   diacritics and usually drops the final short 'a' — "Hanumán", "Rávaṇ", "Sítá", "Lakshmaṇ" —
   while `CHARACTERS` is plain ASCII, so **0 of 1,656 Ramayana chunks were tagged "Hanuman"**
   despite 135 mentions, and "Lakshmana" missed all 563 "Lakshman". Nearly every Ramayana
   `characters` payload was `[]`. Fixed in `ingestion/chunker.py` via diacritic normalisation
   plus an optional trailing 'a' — gated at a 5-character minimum stem so "Rama"/"Sita" don't
   degrade to the English words "ram"/"sit" (22 literal "sit"s and 3 actual sheep in the text).
   Ganguli's Mahabharata is plain ASCII and was unaffected; verified no regression there.
   After re-ingest: **206 Ramayana chunks tagged Hanuman**, payloads now carry real casts like
   `['Rama', 'Sita', 'Lakshmana', 'Ravana', 'Sugriva', 'Indrajit']`.

This also silently broke the Phase 4 quiz's "character" question type for the Ramayana, since
it builds options from these same tags.

**Production corpus after re-ingest: 9,408 chunks** (Mahabharata 7,597, Ramayana 1,656,
Gita 155). Ramayana chunks were deleted and re-ingested twice (once for junk removal, once for
re-tagging); Mahabharata and Gita were never touched.

### Retrieval quality baseline (measured on the clean corpus, 2026-08-23)
First real measurement, now that the data is trustworthy: **6/8** on a hand-built probe set.
- **Wins from the rebuild**: "What did Krishna teach Arjuna on the battlefield?" → Bhishma Parva
  at rank 1, and "How was Abhimanyu killed?" → Drona Parva at rank 1. **Neither was possible
  before** — both parvas were entirely missing from the corpus.
- **Known miss — cross-book bleed**: "Who is Hanuman?" returns Mahabharata (Anushasana/Shanti)
  and **"Ramayana" is absent from the top-20 entirely**. Likely corpus imbalance (MBh 7,599
  chunks vs Ramayana 1,924) plus Hanuman genuinely appearing in the Mahabharata. This is
  precisely the failure mode the proposed character-graph retrieval boost targets.
- **Known miss**: "What did Bhishma say from the bed of arrows?" misses Anushasana Parva.
- Caveat: top-3 quality is weaker than the 6/8 headline suggests — several "hits" only matched
  within the top-5, not the top-3 actually sent to the LLM.

- [x] **Frontend ↔ backend live integration verified** — 2026-08-23: **10/10 passed** with both
      servers running (uvicorn on :8000, Vite on :3000 — note the app serves on **3000**, not
      Vite's default 5173). Verified by replaying the browser's exact requests including the
      `Origin` header, so CORS breakage would surface as it does in Chrome: CORS preflight on
      `/auth/login` returns `allow-origin: http://localhost:3000`, cross-origin register works,
      Dashboard's three mount-time calls work, **SSE streaming works (33 chunks)**, and the
      quiz/badges/summary pages all get data. Note the frontend calls `http://localhost:8000`
      directly rather than through Vite's proxy, so CORS genuinely applies.
- [x] **Legacy footgun deleted** — `scripts/download_books.py` carried the *same* poisoned
      Gutenberg IDs (`15473` romance novel, `15479` WWI magazine, `24881` Grumpy Weasel) and
      would have silently re-corrupted the corpus if anyone ran it. Removed; README and the
      content-ingestion subagent doc updated.

### Performance work (measured against the live production stack, 2026-08-23)

Measured breakdown — the model was **not** the bottleneck:

| Stage | Before | After |
|---|---|---|
| BM25 cold build (every process start) | **89-92s** | **2.4s** (37× faster) |
| Warm retrieval | 0.3s | 0.3s |
| LLM time-to-first-token | 0.4-0.6s | unchanged (already fast) |
| Full answer generation | 15-25s | ~halved via token cap |
| Repeat question (cache hit) | 0.4s | 0.4s |

- [x] **BM25 index now persists to disk** (`rag/retriever.py`) — startup was scrolling all 9,676
      chunks out of Qdrant Cloud on *every* process start, and because the index is in-process,
      **every worker paid it independently** (so `--workers 4` = 4× the ~90s and 4× the RAM).
      The index is now pickled to `data/.cache/bm25_<collection>_<count>.pkl`, keyed on
      collection + chunk count so it **self-invalidates after a re-ingest** rather than serving
      a stale index. Written via atomic temp-file rename so a crash mid-write can't leave a torn
      cache; any load failure falls back to a rebuild. Verified: 89.0s → 2.4s, identical
      retrieval results from the cached index (Bhishma Parva still rank 1 for the Gita query).
      `data/.cache/` added to `.gitignore`.
- [x] **`groq_max_tokens` lowered 1500 → 400** (`api/config.py`) — the Guru prompt already
      instructs "maximum 3 sentences", but the 1500-token budget let answers run ~350 tokens /
      15-25s of streaming, which is far too long and slow for a 6-15 year old. Measured typical
      answers fit well within 400.
- [x] **🔴 CRITICAL: `GZipMiddleware` was silently defeating SSE streaming entirely.**
      Starlette's `GZipMiddleware` buffers the response until it accumulates `minimum_size`
      (1000 bytes) before deciding whether to compress. On the SSE endpoint that meant the whole
      answer was held and delivered in a single burst at the very end. Measured with
      `Accept-Encoding: gzip` — **which every real browser sends**:

      | | first token | last token | spread |
      |---|---|---|---|
      | gzip (browser) — before | 11.2s | 11.2s | **0.0s** (one burst) |
      | identity (no gzip) | 2.6s | 8.5s | 5.9s (real streaming) |
      | gzip (browser) — after fix | **2.5s** | 8.2s | **5.7s** (real streaming) |

      So streaming had **never actually worked in a browser** — a child saw a blank screen for
      ~11s and then the entire answer appeared at once, making ChatPage's typing indicator and
      progressive-text UI pointless. Fixed with `StreamAwareGZipMiddleware` in `api/main.py`,
      which bypasses compression for SSE paths (`*/stream`) while still gzipping everything
      else (verified: `/openapi.json` still returns `content-encoding: gzip`).
      **End-to-end effect: first token 13.0s → 2.7s in the live frontend integration test.**

      This is the kind of bug only live end-to-end testing finds — every unit and route test
      passed while it was broken, because `TestClient` doesn't negotiate gzip the way a browser
      does.

---

## Phase 7 — User-reported quality bugs (2026-08-28)

Four issues reported from real use: voice output dead, language selection ignored, answers
irrelevant, sentence quality poor. All four traced to concrete causes.

- [x] **🔴 Voice output was completely dead.** Every configured TTS speaker except `ritu` had
      been retired by Sarvam — `meera`, `pavithra`, `maitreyi`, `diya`, `iniya`, `aarohi`, `ria`,
      `amelia` all return `400 Speaker '<name>' is not recognized`. **Phase 1 caused this**: it
      "fixed" the voice inconsistency by aligning `DEFAULT_VOICES` to the README's table, but
      that table lists bulbul:v1-era names. The original code (everything → `aditya`) would
      have worked. Lesson: the live API is the source of truth, not the README.
      Fixed in `multilingual/sarvam.py` — `VALID_SPEAKERS` (38 names verified against
      bulbul:v3), a per-language map using only live speakers, and `resolve_speaker()` so a
      stale `preferred_voice` on an old profile degrades instead of 400-ing the child's audio.
      `bulbul:v2` is also retired ("use v3 instead"). `/speak` now returns audio/wav.
- [x] **🔴 Faithfulness check was silently discarding good answers.** `_keyword_faithfulness`
      scored *"what fraction of the answer's words appear literally in the source?"* — but the
      Guru is instructed to explain warmly for children ("Once upon a time", "as strong as ten
      lions"), and none of that appears in 1880s scripture, so **a better child-facing answer
      scored worse**. "What is dharma?" scored 0.453 against a 0.5 threshold and was replaced
      by "I could not find the answer" — exactly the "irrelevant answers" complaint.
      Replaced with `_faithfulness_score`, which grades only *factual* tokens (proper nouns and
      numbers — what a hallucination actually invents). Measured: word-overlap put real answers
      at 0.45-0.74 against a hallucination at 0.27 (overlapping); the entity metric puts real
      answers at 0.70-0.92 and both test hallucinations at 0.00. Falls back to word-overlap
      when an answer asserts no proper nouns, so a claim-free ramble still must be grounded.
- [x] **Citations counted against the Guru.** The Guru is told to name its source inline, but
      those words live in `source_citation`, not the verse text — so its own correct citation
      scored as an ungrounded invention. `_grounding_context()` now includes citations.
- [x] **🔴 Language selection ignored after the first turn.** A fresh student's first Hindi
      question worked, but every later turn reverted to whatever language the session started
      in. Prior turns act as few-shot examples: several English exchanges outweigh one
      "respond in Telugu" instruction. `history_to_messages(history, language=...)` now drops
      turns recorded in a different language (each turn already stored its language; note
      `save_message` spreads metadata to the document root, so it reads top-level).
      Verified switching en→hi→te→ta→bn→en in one session: 100/95/94/97/92/100% target script.
- [x] **Fallback messages were English-only** — a child who picked Telugu got a sudden English
      sentence at exactly the moment they were already confused. `NO_ANSWER_MESSAGES` and
      `OUT_OF_SCOPE_MESSAGES` now cover all 14 supported languages (generated with
      sarvam-105b-conversations, script-verified; the Sanskrit one needed a manual fix where
      two words had fused).

Tests: back to the **101 passed / 12 pre-existing** baseline. Three tests broke during this
work and were fixed rather than suppressed — two were legitimate signals (the citation-grounding
bug, and `FakeMongo` lacking the `.client` the health check now pings), and
`test_default_voices_present` was *asserting the retired speaker names*, so it passed while
voice was dead. It now asserts membership in the verified-live set instead of hardcoding names.

Live verification: **11/11** — CORS, register, profile/progress/welcome/badges/summary, quiz,
TTS (94KB audio/wav), SSE streaming (28 chunks, first token 2.0s).

- [x] **🔴 SSE was silently deleting text from every streamed answer.** Reported symptom: an
      answer that began mid-word ("**మంతుడు**…" — the "హను" of "హనుమంతుడు" was gone). Cause:
      `api/routes/guru.py` emitted `f"data: {chunk}\n\n"` with the chunk interpolated raw. A
      newline is SSE's field separator, so a chunk containing one produced `data: ` followed by
      a bare line, and both the frontend (`if (!line.startsWith("data: ")) continue`) and any
      spec-compliant client discarded it. The model emits a **leading `\n`** on most answers
      plus paragraph breaks mid-answer, so text was lost from essentially every response —
      measured on one answer: 1 leading + 5 internal newlines, each a truncation point.
      Fixed by JSON-encoding chunks server-side and JSON-decoding client-side. Also fixed a
      second latent corruption: the client decoded each network packet independently, so an SSE
      line split across packets was mangled — it now buffers across reads.
      Verified: streamed text arrives complete, leading newline and all 5 paragraph breaks
      intact.

**Result on the reported question** ("explain me what hanuman did in war"): now correctly
answers from Yuddha Kanda — *"the giant smote Hanuman on the chest and throat, yet the devoted
monkey struck back with a tremendous fist"* — grounded 0.94 (en) / 1.00 (te), with the Telugu
version equally accurate. The earlier nonsensical reply combined the SSE truncation with the
over-strict faithfulness check.

**Still open — retrieval ranks the wrong episode.** For "what hanuman did in war" the top 3
chunks are Vana Parva (Hanuman *meeting Bhima* — not a war) and the actual war passage,
Yuddha Kanda, only reaches the LLM because `top_k_rerank=5` includes rank 4. That's fragile: at
`top_k_rerank=3` this question would fail. Root cause is that section names are metadata only —
"Yuddha Kanda" literally means "Book of War", but the words aren't in the embedded text, so a
child asking about "war" can't match it. A fix would be to include an English gloss of the
section name in the indexed text (requires re-ingest).

**Still open — the sources list is misleading.** It lists all retrieved chunks in retrieval
order, so the reply above cites three Vana Parva passages first while the answer actually draws
on Yuddha Kanda. A parent checking the citation would be misled.

## Phase 8 — Voice choice + source re-sourcing (2026-08-28)

### Selectable Guruji voice (was: female-only, user asked for male or a choice)
- [x] **Default voice changed to male** — `anand` ("Guruji, warm male"). Guruji reads as a male
      teacher and the product owner asked for it; the previous defaults were all female.
- [x] **Voices are now user-selectable.** `multilingual/sarvam.py` gained `MALE_SPEAKERS` /
      `FEMALE_SPEAKERS` / `SPEAKER_GENDER` (gender per Sarvam's bulbul:v3 docs) and a curated
      `SELECTABLE_VOICES` set of 8 — 4 male (anand, aditya, advait, gokul), 4 female (ritu,
      kavitha, shruti, suhani). The full 38 would overwhelm a child. **`varun` is deliberately
      excluded**: Sarvam documents it as a deep, dramatic villain/suspense voice — wrong for a
      children's teacher, even though the API accepts it.
- [x] `GET /api/v1/audio/voices` returns the list plus the student's current voice;
      `PATCH /api/v1/student/preferences {"preferred_voice": …}` saves it (endpoint already
      existed); `SarvamTTS` now takes a `speaker` and `/speak` passes the student's choice.
      An unknown/stale voice degrades via `resolve_speaker()` instead of 400-ing the audio.
- [x] **Frontend picker** — `frontend/src/components/VoicePicker.tsx` on the Dashboard:
      voices grouped by gender with badges, `role="radiogroup"`/`aria-checked`, per-voice
      "hear it" preview, toast feedback, `ErrorState` with retry on load failure, and a
      `StudentDataContext.refresh()` so the choice propagates app-wide. Because `/speak` uses
      the *saved* voice, previewing an unselected voice saves first then plays, so the preview
      always matches what's heard.
      Verified: typecheck clean, lint 0 warnings, 12/12 tests, build succeeds, and driven
      live in a real browser (keyboard-only path included) against the running backend.
      No browser automation dependencies were left in `package.json`.

### Source re-sourcing — decision record
Current sources are Victorian verse: Edwin Arnold 1885 ("How hath this weakness taken thee?")
and Griffith's rhyming Ramayana with diacritics ("Hanúmán", "Rávaṇ"). Beyond being unreadable
for a 6-15 year old, this is a **direct cause of poor retrieval**: a child types "war"/"monkey"
while the text says "yuddha"/"Vánar", so neither lexical nor semantic matching lands.

Decided (product owner, 2026-08-28): **replace Gita + Ramayana with verse-level modern-English
datasets; keep Ganguli for the Mahabharata.**
- **Gita** → [`gita/gita`](https://github.com/gita/gita), **Unlicense**. 701 verses from Shri
  Purohit Swami (one of 5 complete English translators in the set), modern prose. Makes the
  documented `[BG.2.47]` citation format literally true instead of a paragraph approximation.
- **Ramayana** → [`Ashutosh-Vijay/Valmiki_Ramayan_Dataset`](https://github.com/Ashutosh-Vijay/Valmiki_Ramayan_Dataset),
  **MIT**. 23,291 shlokas across **all 7 kandas** — including **Uttara Kanda, entirely absent
  today**. Use the `explanation` field (clean prose); `translation` is a word-by-word Sanskrit
  gloss and would be *worse* than what we have. Plain-ASCII names also dissolve the diacritic
  bug that left 0 of 1,656 Ramayana chunks tagged "Hanuman".
- **Mahabharata stays on Ganguli.** [Itihasa](https://github.com/rahular/itihasa) (Dutt 1895)
  was evaluated and **rejected**: its published data is randomized train/test splits, which
  destroys narrative order and would make the corpus worse; no license file; and the paper
  documents verse misalignment against the original.

### Re-source executed and live (2026-08-28)
- [x] `scripts/prepare_data.py` rewritten for the two dataset-driven books (Mahabharata's
      Gutenberg path untouched and verified byte-identical). `ingestion/chunker.py` gained
      `format_shloka_marker()` so Ramayana citations can name the real shloka range per sarga —
      gated strictly on `Book.RAMAYANA`, zero behaviour change for MB/BG.
- [x] **Data defects found and fixed during conversion** (this is why the corpus is trustworthy
      now): the Gita join required `verse_id` → `verse.json` because rows don't carry their
      chapter; BG.2.48 had a `"Revised:"` editorial artifact. In the Ramayana, ~530 rows embed
      an untranslated Sanskrit colophon inside the English, and 5 rows are literal `"Missing"`/
      `"In Progress"` placeholders. Most importantly the implementing agent caught **its own
      bug**: a naive "cut at first non-ASCII byte" cleaner silently dropped 40%+ of the sentence
      on 357 rows (and everything on 115 rows with a leading BOM) — found by *measuring content
      loss*, not by eyeballing samples. Residual: 5 rows (0.02%) still lose trailing
      philological footnote text; accepted and documented.
- [x] **Production re-ingest done.** Deleted only `book=ramayana` and `book=bhagavad_gita`,
      cleared `data/checkpoints/embedded_ids.json` (the documented gotcha), re-ingested.
      **Corpus: 10,939 chunks** — Mahabharata 7,597 (**untouched**), Ramayana 3,217 (was 1,656;
      now includes Uttara Kanda), Gita 125 chunks covering all 700 real verses.
      Qdrant write timeouts recurred mid-ingest as before; resumed cleanly.
- [x] **Diacritic bug is now moot** — the new source is already plain ASCII:
      **531 Ramayana chunks tagged Hanuman** (was 0 pre-fix, 206 post-fix on the old corpus).

### Result — retrieval eval on the new corpus: **14/14, 13 of them at rank 0**
(previous best on the old corpus: 9/12 baseline → 12/12 after the character-boost work)
- The user's reported failing question, "explain me what hanuman did in war", now retrieves
  **all five passages from the Ramayana** (Sundara + Yuddha Kanda) at rank 0 and answers
  accurately at faithfulness **0.97** — *"Nikumbha attacked him, Hanuman was lifted into the
  air... struck back with his hard adamant fist"*. Previously it retrieved Mahabharata Vana
  Parva (Hanuman *meeting Bhima* — not a war) and produced a factually wrong answer with a
  wrong citation.
- "What did Krishna teach Arjuna on the battlefield?" now hits the **Bhagavad Gita** at rank 0.
- Uttara Kanda questions work at all for the first time.
- Citations are now genuinely verse-precise: `BG.2.47` is the real verse, and Ramayana reads
  `Yuddha Kanda (Kanda 6), Sarga 77, Shlokas 16–23; Sarga 78, Shlokas 1–4` — multi-sarga chunks
  enumerate each range rather than a flat min/max that would imply a false span.

Verification: `pytest` **101 passed / 12 pre-existing**, live stack **11/11** (TTS 94KB audio,
SSE 48 chunks first token 2.6s).

---

## Phase 9 — Retrieval correctness (2026-08-28)

Triggered by a reported answer: "Why did Arjuna hesitate on Kurukshetra?" returned a passage
about **Uttara** (Virata's son panicking at the Kaurava army, `MB.4.37`) — wrong character,
wrong event, wrong book. Four distinct bugs behind it.

- [x] **🔴 Dense and BM25 were indexing different text.** `ingestion/embedder.py` embedded
      `c.text` — the *labeled* text, so `[MB.3.146]` citation markers were embedded as content
      and diluted every vector — while BM25 used `clean_text`. The `Chunk.clean_text` field
      comment has always read *"text without labels (for embeddings)"*; the embedder just never
      honoured it. Now embeds `clean_text`. **This degraded every query in the app**, not just
      this one.
- [x] **🔴 Section titles were invisible to retrieval.** Gita chapter 1 is literally
      *"Arjuna Visada Yoga"* — the yoga of Arjuna's **despondency** — but titles were metadata
      only, so "hesitate"/"sad" matched nothing, and the Gita is ~1% of the corpus (125 chunks
      vs 7,630 Mahabharata) so battlefield passages drowned it. Added `SECTION_GLOSS` in
      `ingestion/chunker.py`: an English gloss for all 43 sections (18 parvas, 7 kandas,
      18 chapters), prepended to the embedded text. Also fixes the earlier "Yuddha Kanda means
      Book of War but never matched 'war'" gap.
- [x] **🔴 Pronunciation coach produced nonsense corrections.** It told the child *"you said
      Kurukshetra, we should call it Kurukshetra"*. **27 of 34 patterns match the correct
      spelling** (e.g. `r"\bkrishna\b|\bkrushna\b"` → "Krishna"), so spelling a name correctly
      triggered a bogus correction — on most questions. Now skips when the matched token equals
      the target; genuine misspellings ("raam"→Rama, "bheem"→Bhima) still caught.
- [x] **Two bugs I introduced while fixing the above, caught before shipping:**
      - The gloss made `clean_text`'s first 60 chars identical per section, and
        `Chunk.make_id` hashes only `text[:60]` — **11,287 chunks collapsed to 3,166 unique
        ids** and ingest silently dropped the rest. Found because the ingested count didn't
        match the expected count. Fixed by hashing the body, and `make_id` now hashes the full
        text (that truncation was a latent pre-existing hazard: overlapping chunks legitimately
        share their opening 60 chars, which had been silently merging 317 distinct chunks).
      - Tagging ran on the glossed text, and the glosses name characters ("Abhimanyu's death"),
        which would have marked every Drona Parva chunk as being about Abhimanyu — poisoning
        the metadata the character-boost retrieval and quiz questions depend on. Tagging now
        uses the body; verified 0 false tags across 430 Drona Parva chunks.

**Result** — "Why did Arjuna hesitate on Kurukshetra?":
`Virata Parva (Uttara) @ 0.544` → **`Bhagavad Gita — Arjuna Visada Yoga (Chapter 1) @ 0.821`**,
with 3 of the top 5 from Gita chapter 1.

**Corpus after re-ingest: 11,118 chunks** (Mahabharata 7,630, Ramayana 3,363, Gita 125). The
169-chunk shortfall vs the 11,287 generated is genuine duplicate passages collapsing, which is
correct behaviour.

**Key incident (resolved):** the `SARVAM_API_KEY` was briefly replaced with a **Groq** key
(`gsk_…`, 56 chars vs Sarvam's 36), giving 403 on chat and voice while Qdrant/Mongo/retrieval
stayed healthy (embeddings are local). Restored. **Note for future debugging: the LLM client is
built once at startup, so the server must be restarted after changing the key** — the running
process holds the old one even though `get_settings()` re-reads `.env`.

**End-to-end verified after the fix.** "Why did Arjuna hesitate on Kurukshetra?" now answers
from the right text in both languages:
- **en**: *"Arjuna stood in his chariot and looked at the battlefield. He saw fathers,
  grandfathers, uncles, cousins, sons, and grandsons, and his heart melted with pity. In Shloka
  BG.1.26…"* — grounded, cited to `Bhagavad Gita — Arjuna Visada Yoga (Chapter 1)`.
- **te**: 98% Telugu script, same content (heart melting, hands trembling, throat dried, the
  Gandiva slipping) — and **no more bogus pronunciation correction**.
Live stack **11/11** (TTS 78KB audio/wav, SSE 34 chunks, first token 1.9s).

**Test baseline improved: 12 pre-existing failures → 4.** The 7 `TestShlokaChunker` failures and
`TestPronunciationTracker::test_no_errors_correct_spelling` now pass as a side effect of the
chunker and pronunciation fixes. The remaining 4 are genuinely stale assertions:
3 `TestGuruTeacher` prompt-text checks against an since-edited prompt, and `TestAuth`
referencing `pwd_context` which the code replaced with direct `bcrypt`. **New baseline: 109
passed / 4 failed.**

---

## Phase 10 — Conversational quality (2026-08-28)

Reported: the chat reads like a Q&A bot, not a conversation — same sentence structure every
time. Measured over 6 consecutive answers before any change: **6/6 opened by addressing the
student by name**, 3/6 opened "let me paint a picture", 2/6 quoted a prompt example verbatim,
4/6 ended with a "📖 From:" footer.

- [x] **The prompt was handing the model a script.** `LEVEL_INSTRUCTIONS` listed example lines
      ("Oh what a wonderful question!", "You are asking exactly what great scholars ask!",
      "Once upon a time…") as *illustrations of tone*, and the model reused them verbatim as a
      template. Rewritten to describe a **manner rather than phrases** — no quoted lines at all.
- [x] **Added explicit conversation framing** to `GURU_SYSTEM_PROMPT`: continue from earlier
      turns rather than reintroducing the subject; vary how each reply begins and **don't open
      with the child's name every time**; vary reply *shape* (a small question deserves two or
      three sentences, not a story); only ask a question back when genuinely curious; never
      reuse a sentence pattern already used in the conversation; answer what was actually asked.
- [x] **Removed the "📖 From:" footer requirement.** It made every message end like a database
      record, contradicted the prompt's own no-emoji rule, and was the source of the leaked
      internal scaffolding a user saw (`[Passage 3 | Ref: MB.3.150-151]`). Citations are now
      spoken inline only; the UI shows sources separately.
- [x] **🔴 Follow-up questions didn't work at all** — the deeper cause of "it doesn't feel like
      a conversation". Retrieval never saw the conversation, so pronouns resolved to nothing:
      *"Why did **he** hesitate?"* returned the fallback, *"What did Krishna tell **him**?"*
      answered about **Karna**, and *"Was **he** still afraid?"* answered about **Utanka**, an
      unrelated character. Added `build_retrieval_query()` in `rag/pipeline.py`: when a question
      is short and leans on a pronoun/ellipsis, the recent user turns are prepended **for
      retrieval only** (never into the Guru's prompt), so the subject is recoverable without
      paying for an extra LLM rewrite call.
- [x] **Cache correctness follow-on**: an elliptical follow-up ("what happened next?") means
      something different at each point in a conversation, so caching it under its raw words
      would replay a stale answer. Follow-ups now bypass the answer cache in both directions.

**Result** — the same four-turn exchange that previously derailed:
> *Who is Arjuna?* → "He is the son of Kunti, also called Dhananjaya…"
> *Why did **he** hesitate on Kurukshetra?* → "He looked out over the field and saw his own
> grand-uncles, his teachers, and his cousins standing there with weapons in hand…"
> *What did Krishna tell **him** then?* → "He reminded Arjuna that a soul does not truly die
> when the body falls, just as a person changes clothes when the old ones wear out…"
> *Was **he** still afraid after that?* → "Fear did not vanish from his heart in a single
> breath, for the weight of facing his own family is not something that lifts overnight."

Openers after the change, across 6 unrelated questions — all distinct, none using the name:
"Arjuna is the son of Pritha…", "In the second chapter of the Gita…", "Imagine a figure so
swift…", "It is one of those words…", "The texts tell us that…", "She is the princess of
Panchala…". All scripted phrases now appear in **0/6** answers.

Verification: `pytest` **109 passed / 4 pre-existing**, live stack **11/11**.

**Testing note worth remembering:** conversation history only persists for a student that
actually exists in Mongo. In-process tests using synthetic `student_id`s get an empty history,
so multi-turn behaviour **cannot** be reproduced that way — it must be tested through the API
with a registered student. This masked the follow-up bug in earlier in-process testing.

**Still open — name transliteration.** In non-English replies the child's name is rendered into
the target script (a test user named "Switch" became "சுவிட்ச்"). Prompt-level fix in
`guru/teacher.py` if it matters to you.

**Still open — the sources list is misleading.** It lists retrieved chunks in retrieval order,
so a reply can cite "the first chapter of the Gita" in its text while the sources panel shows a
Mahabharata passage. Worth aligning the panel to what the answer actually used.

---

## All five phases complete (2026-08-23)

Every phase from the original `IMPLEMENTATION.md` plan (written 2026-08-16) has now landed and
been independently verified: the safety/scoring pipeline actually runs in production, the
backend is non-blocking/rate-limited/cached, the frontend is a bright/playful/accessible
redesign, quiz mode + badges + a parent summary view exist end-to-end, and there's now real
test coverage plus a CI workflow. Remaining work is the roadmap in `FEATURES.md` (P0: data
retention/parental-consent flow, content moderation; P1/P2 items) — none of it was in scope for
this pass and none of it is currently blocking anything shipped so far.

---

*Last updated: 2026-08-16.*
