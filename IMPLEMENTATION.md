# GyanaDev — Implementation Plan

This document is the technical audit and phased execution plan for turning GyanaDev into a
correct, secure, performant, and genuinely child-friendly product. It was produced by a
full-codebase review (backend + frontend) on 2026-08-16.

**How to use this file:** read the relevant section before starting backend or frontend work.
Findings are snapshots — always re-check the cited file before trusting a claim, since code
moves. Track execution against `PROGRESS.md`, and check there first to see if a finding below
has already been fixed.

---

## 1. Architecture overview

**Documented flow** (per README): request → scope guard → retrieval → guru prompt → generation →
faithfulness check → save to memory.

**Actual flow in production** (verified by direct read of `api/routes/guru.py` and
`api/main.py`):

```
POST /api/v1/guru/ask
  → auth.get_current_student           (JWT decode + Mongo lookup)
  → guru.py::_prepare()
      → SessionManager.get_session_context()   (Mongo: student + history)
      → PronunciationCoach.detect_errors()      (sync, no DB write)
      → pipeline.retriever.retrieve()           (Qdrant dense + local BM25, direct call)
      → pipeline.guru.format_context() / build_system_prompt()
  → pipeline.guru.generate()                    (blocking OpenAI-SDK call to Sarvam)
  → session_mgr.save_turn()                     (Mongo write)
  → return {"is_grounded": True, ...}            (hardcoded, not measured)
```

`GyanadevaRAGPipeline.answer()` (`rag/pipeline.py:146-260`) — the class that actually wires
scope guard → retrieval → generation → faithfulness check → score updates — is **defined but
never called**. `api/routes/guru.py::_prepare()` (lines 47-85) only reaches into the pipeline
object for its lazy-init `.retriever`, `.guru`, and `.mongo` properties and reimplements the
rest inline, skipping the safety/scoring logic entirely. This is the single most important fact
about this codebase to know before touching the chat flow.

Module map:
- `api/` — FastAPI app, routes (`auth` mounted from `auth/routes.py`, `guru`, `audio`, `profile`,
  `health`), `api/config.py` (pydantic-settings, `.env`-driven).
- `auth/` — bcrypt (direct `bcrypt`, not passlib) + `python-jose` JWT, 7-day expiry.
- `db/` — `mongo_store.py` (sync `MongoStore` for scripts/health + async `AsyncMongoStore` for
  the API), `qdrant_store.py` (sync wrapper), `schemas.py` (TypedDicts).
- `rag/` — `retriever.py` (`HybridRetriever`: dense Qdrant + local BM25, alpha-weighted merge),
  `guardrails.py` (`Guardrails`: scope check, faithfulness check, child-safety regex),
  `pipeline.py` (`GyanadevaRAGPipeline` — the unused orchestrator).
- `ingestion/` — `chunker.py` (`ShlokaChunker`, verse-aware `[BOOK.chapter.verse]` citations),
  `embedder.py` (checkpointed local embedding), `ingest.py` (CLI).
- `guru/teacher.py` — builds `GURU_SYSTEM_PROMPT`, calls `groq_client`.
- `groq_client/client.py` — despite the name/package, uses the `openai` SDK pointed at Sarvam's
  OpenAI-compatible endpoint. The actual `groq` package (in `requirements.txt`) is unused.
  Embeddings are local `sentence-transformers` (`all-MiniLM-L6-v2`).
- `memory/` — `session_manager.py` (session resume, turn saving, streak/score updates — the
  score-update method is defined but never called), `pronunciation_tracker.py`.
- `multilingual/sarvam.py` — language detection (Unicode script ranges + `langdetect`
  fallback), STT/TTS (sync `requests` + async `aiohttp`).
- `frontend/` — React 18 + Vite 5 + TypeScript, React Router v6, axios. No Tailwind, no design
  system, no state library — see §Frontend findings below.

---

## 2. Audit findings

### 2.1 Critical correctness

| Finding | Location |
|---|---|
| Safety pipeline (`GyanadevaRAGPipeline.answer()`) is dead code — scope guard and faithfulness check never run on live traffic | `rag/pipeline.py:146-260` (defined), `api/routes/guru.py:47-107` (bypasses it) |
| `is_grounded: True` is hardcoded in the API response regardless of actual grounding | `api/routes/guru.py:104` |
| CORS is hardcoded wide open (`allow_origins=["*"]`), ignoring `settings.cors_origin_list` entirely | `api/main.py:26-27` vs. the unused `api/config.py:57-59` |
| TTS pre-truncates answers to 500 chars before calling `speak_async`, even though `SarvamTTS._chunk_text()` already does proper sentence-aware chunking for long text | `api/routes/audio.py:50`, chunker at `multilingual/sarvam.py:251-267` |
| `/health/ready` has a `NameError` risk: `s = get_settings()` is set inside the Qdrant `try` block, then reused inside the separate Mongo `try` block — if the Qdrant block throws before that line runs, the Mongo check raises `NameError` instead of degrading gracefully | `api/routes/health.py:29` (defined), `:40` (reused) — confirmed by direct read |
| Scores/streak never update after a turn — `session_mgr.update_scores_after_turn()` is defined and `MongoStore.update_scores()` is fully wired, but nothing in the live route calls it, so "teaching level adapts to knowledge score" is inert | `memory/session_manager.py:140-159` (defined, unused), `db/mongo_store.py:142-156` |
| Pronunciation errors detected in **text** chat are never logged — `guru.py::_prepare()` uses the sync `detect_errors()`/`build_correction_message()` pair instead of the async `log_and_build_correction()` that persists to Mongo, so `GET /api/v1/student/pronunciation` stays empty for any student who never used voice input | `api/routes/guru.py:64-65` vs. `memory/pronunciation_tracker.py` |

### 2.2 Performance

- **Every LLM call blocks the event loop.** `groq_client/client.py` instantiates a sync
  `openai.OpenAI` client; `generate()`, `generate_with_history()`, `stream_with_history()` make
  blocking HTTP calls from inside `async def` route handlers with no `asyncio.to_thread` /
  `run_in_executor` / async client anywhere in the codebase (confirmed via grep). Under any
  concurrent load this serializes all requests per worker.
- **Embedding + Qdrant search are also synchronous blocking calls inside async routes** —
  `rag/retriever.py:93` (`sentence-transformers.encode()`, CPU-bound) and `rag/retriever.py:99-103`
  (sync `qdrant_client.search`), called from `api/routes/guru.py:68-72`.
- **BM25 index built lazily and synchronously on the first real request** via a full
  `qdrant.scroll_all()` (`rag/retriever.py:60-80`, `db/qdrant_store.py:200-218`), with zero
  warm-up in `lifespan()` (`api/main.py:13-22`) — first user pays full cold-start cost inline.
  It's also **never refreshed**, so newly ingested chunks are invisible to keyword search until
  process restart.
- **Three independent `AsyncMongoStore` singletons** (separate Motor connection pools), none
  ever closed: `auth/routes.py:26-33`, `api/routes/profile.py:20-27`,
  `rag/pipeline.py:82-89`. Should be one client on `app.state`, opened/closed via `lifespan`.
- **`/health/ready` creates fresh, unclosed Qdrant + Mongo clients on every call**
  (`api/routes/health.py:26-44`) — expensive if hit by a load balancer/uptime monitor
  periodically.
- **New `aiohttp.ClientSession()` per TTS/STT request** instead of a shared pooled session
  (`multilingual/sarvam.py:129-136,219`).
- **No embedding-model/BM25 warm-up at startup** — `lifespan()` only logs, doesn't preload.

### 2.3 Cost

- **No LLM response caching** — repeated/near-identical questions (very common for a children's
  FAQ-heavy product, e.g. "Who is Arjuna?") always trigger a fresh Sarvam-M call.
- **Off-topic questions pay full cost** because the scope guard never runs in production (§2.1)
  — every question, on- or off-topic, pays for embedding + Qdrant search + LLM generation.
- **Faithfulness check never runs**, so there's no mechanism catching/replacing ungrounded
  answers before they reach a child, despite the code existing (`rag/guardrails.py`).

### 2.4 Security

- **CORS wide open regardless of `.env`** — biggest concrete misconfiguration (§2.1).
- **No rate limiting anywhere** (grep for `ratelimit|rate_limit|slowapi` — zero matches).
  `/auth/login` and `/auth/register` are open to brute-force/credential-stuffing; registration
  returns a distinct `409` for existing emails (`auth/routes.py:66-71`), a user-enumeration
  oracle; `/api/v1/guru/ask` has no per-user/IP throttle despite being cost-bearing.
- **JWT has no revocation** — 7-day expiry (`api/config.py:44`), no refresh rotation, no
  server-side blacklist/logout, no `jti`. A leaked token is valid for a full week.
- **`.env_1.example`'s placeholder `JWT_SECRET_KEY`** (`change_this_to_a_random_64_char_hex_string`)
  has no runtime check rejecting it if a deploy forgets to change it.
- **No input length cap on `question`** (`api/routes/guru.py:22`, no `max_length`) — unlike
  `RegisterRequest` which does have field constraints (`auth/models.py:15-18`).
- **Scope guard is weak even when active, and currently isn't active at all** —
  `Guardrails.is_in_scope()` (`rag/guardrails.py:89-104`) auto-allows any text containing a
  single non-Latin-script character (`ord(ch) > 0x0900`), trivially bypassable, and defaults to
  "allow" for anything not on a small hardcoded blocklist.
- **No content moderation/profanity filter** on user input before it hits the LLM prompt and
  gets logged verbatim to Mongo (`memory/session_manager.py:112-126`).
- **No account-deletion/data-export/parental-consent flow** — relevant given the product
  collects a child's name, email, and age (`auth/models.py:14-19`) under India's DPDP Act 2023.
- **`/health/ready` is unauthenticated and leaks raw exception text** (connection errors, etc.)
  to any caller (`api/routes/health.py`).
- **Silent bcrypt truncation at 72 bytes** with no user-facing warning
  (`auth/models.py:52,60`) — edge case, low severity, but multi-byte Indic-script passwords
  could truncate mid-character.

### 2.5 Code quality

- **Duplicated retrieval/prompt-building logic** between `rag/pipeline.py::answer()` and
  `api/routes/guru.py::_prepare()` — two implementations of the same flow that have already
  drifted (one has guardrails, the other doesn't).
- **Unused dependencies in `requirements.txt`**: `groq` (real SDK never imported — `openai` is
  used instead), `tiktoken` (token counts approximated with `len(text)//4` instead, e.g.
  `ingestion/chunker.py:168,254`), `structlog` (only referenced in test mocks; real logging uses
  `logging.basicConfig`), `aiofiles` (never imported), `httpx` (never imported directly).
  `qdrant_client` and `qdrant-client` are listed as two separate lines for the same package.
- **Three different "default voice" values** across the codebase: `multilingual/sarvam.py:31-37`
  maps every language to `"aditya"`, `db/schemas.py:104` defaults `preferred_voice` to
  `"amelia"`, and the README documents a third, per-language voice table
  (`README.md:551-561`) — none agree.
- **Two independent "prepare data" scripts** — `scripts/prepare_data.py` (primary/documented)
  and `scripts/download_books.py` (README calls it "legacy") — candidate for removal if truly
  superseded.
- **`tst.py`** (repo root) unconditionally deletes the entire Qdrant collection with no
  confirmation, dry-run, or arg parsing — dangerous to leave in a shared repo.
- **Broad exception handling swallows real errors without logging** —
  `api/routes/guru.py:44-45` (`get_welcome`) and per-check handlers in `api/routes/health.py`.
- **Logging PII** — `auth/routes.py:85,121` log full name/email/UUID in plaintext INFO logs on
  every register/login, with no redaction policy, for a children's product.
- **README documents `POST /api/v1/audio/ask`** (combined voice pipeline) which doesn't exist
  in `api/routes/audio.py` — the frontend currently does STT → text-ask → TTS as 3 separate
  round trips instead of one server-side pipeline call.
- **Content-data coverage overstated** — only 4 of 18 Mahabharata parvas and 1 of 7 Ramayana
  kandas are present in `data/sources/`, while `db/schemas.py:105` correctly defaults new
  students to `bhagavad_gita` (the only fully-populated book).
- **`api/routes/health.py`'s Groq-key check is checking the wrong prefix** — it validates
  `s.groq_api_key.startswith("gsk_")`, but `groq_api_key` is just an alias for
  `sarvam_api_key` (`api/config.py:72-74`) and Sarvam keys don't use the `gsk_` prefix, so this
  check will effectively always report `invalid_key` regardless of whether Sarvam is actually
  configured correctly. Found during Phase 1 (2026-08-16), not yet fixed — out of scope for the
  three `/health/ready` bugs assigned to that phase.

### 2.6 Testing

`tests/test_all.py` (563 lines) unit-tests `ShlokaChunker`, `Guardrails`, `LanguageDetector`,
`PronunciationCoach`, `SarvamTTS` chunking, `Guru` prompt-building, `SessionManager`, and auth
utility functions — all with dependencies mocked at import time.

**Missing entirely:**
- No route-level integration tests (`TestClient`/`httpx`) for any endpoint — this is exactly why
  the dead-safety-pipeline bug (§2.1) would never be caught: `Guardrails` is unit-tested in
  isolation, but the wiring that actually matters is untested.
- No tests for `rag/pipeline.py::GyanadevaRAGPipeline` or `rag/retriever.py::HybridRetriever`
  (the core dense/BM25 merge-and-rank algorithm is completely untested).
- No tests for `db/mongo_store.py`/`db/qdrant_store.py` (even against a mock — e.g.
  `update_streak`'s timezone-aware date-diff logic, `db/mongo_store.py:158-184`).
- No tests for `groq_client/client.py`'s `<think>`-tag stripping / streaming buffer state
  machine (`groq_client/client.py:102-169`).
- No concurrency/load tests — nothing would catch the blocking-event-loop issue (§2.2).
- No frontend tests of any kind.

### 2.7 Frontend findings (condensed — see `frontend.md` subagent for redesign work)

- **No design system at all.** Tailwind is not even a dependency in `package.json` despite the
  README describing this as a Tailwind app. All styling is inline `style={{...}}` objects plus
  one `<style>` block injected via `document.createElement` in `src/main.tsx`. Colors/radii are
  repeated magic literals across all 4 page files.
- **Dark "luxury/mystical" theme** (near-black `#030306` background, gold `#ff8008→#ffc837`
  gradient, `Cinzel` serif headings, glassmorphism) — reads as an adult premium-SaaS aesthetic,
  not suited to a 6-15 audience (low-contrast secondary text, no mascot/illustration, no
  playful shapes).
- **No animation library** — raw CSS `@keyframes` only, no `prefers-reduced-motion` handling.
- **Zero accessibility**: no `aria-*`/`alt`/`role` anywhere; the voice-record button
  (`ChatPage.tsx:355-372`) is bound to mouse/touch events only — not keyboard-operable at all;
  likely-failing color contrast on secondary text.
- **No code-splitting** (`React.lazy` unused), **no memoization** (`useMemo`/`React.memo`
  unused) — streaming chat re-renders the entire message list on every token
  (`ChatPage.tsx:173-178`).
- **No shared data cache** — Dashboard and Progress pages each independently refetch
  profile/progress on every mount with no Context/React Query/SWR.
- **456KB of dead, mislabeled image assets** in `public/` (six `.png`-named files that are
  actually JPEG, zero references anywhere in `src/`).
- Global CSS/fonts injected via JS at runtime instead of static `index.html`/`.css` — FOUC and
  delayed webfont discovery risk.
- No ESLint/Prettier, no `vitest`/testing-library, no `lint`/`test`/`typecheck` npm scripts.

### 2.8 Source-data integrity — CRITICAL (audit added 2026-08-23)

The corpus under `data/sources/` is structurally corrupted. This is the highest-severity finding
in this document and it invalidates the product's headline promise ("teaches only from verified
sacred texts, cites precise shlokas"). **Nothing here is a retrieval-algorithm problem — it is a
data problem**, and no change to embeddings, hybrid weighting, GraphRAG, or agentic retrieval
fixes any of it.

**1. `data/sources/mahabharata/01_adi_parva.txt` is not the Mahabharata.** It contains *Love
Stories* by Mary Roberts Rinehart (1919, an American romance short-story collection). Verified:
zero occurrences of "Krishna", "Arjuna", "Yudhishthira", or "Bhishma" in the entire 401KB file;
287 occurrences of `he said` / 123 of `she said`. Any chunk ingested from this file is served to
children as Mahabharata scripture, cited as `[MB.1.x]` "Adi Parva".

**2. Every Mahabharata filename is wrong.** Actual contents, by `BOOK n` declarations inside the
files:

| Filename (claims) | Actually contains |
|---|---|
| `01_adi_parva.txt` (Adi, Parva 1) | Mary Roberts Rinehart, *Love Stories* — not the epic at all |
| `02_sabha_parva.txt` (Sabha, Parva 2) | Books 1-3 (Adi, Sabha, Vana) |
| `03_vana_parva.txt` (Vana, Parva 3) | Books 8-12 (Karna, Shalya, Sauptika, Stri, Shanti) |
| `04_virata_parva.txt` (Virata, Parva 4) | Books 13-17 (Anusasana, Ashvamedha, Asramavasika, Mausala, Mahaprasthanika) |

**3. Citations are therefore systematically and confidently wrong.**
`ingestion/ingest.py::_section_num_from_file` (line ~28) derives `section_number` **purely from
the filename's numeric prefix** (`SECTION_NUM_RE = ^(\d+)`), then looks up `section_name` in
`chunker.py::PARVA_NAMES`. So a passage from Anusasana Parva (book 13) is emitted as
`[MB.4.…]` → *"Mahabharata — Parva 4 (Virata Parva)"*. This is worse than an uncited answer: the
citation looks authoritative and is false. Same bug class as a hallucination, but originating in
the data layer where the faithfulness check cannot catch it (the text *is* faithfully retrieved
from the indexed chunk — the chunk's own provenance metadata is what's wrong).

**4. The Ramayana is one file containing Books I-VI**, all labeled `01_bala_kanda.txt` →
"Bala Kanda (Kanda 1)". So Yuddha Kanda passages are cited as Bala Kanda.

**5. Verse numbers are largely fabricated.** Real `[MB.x.y]` labels are sparse relative to file
size (122 labels in the 3.6MB file, 1946 in the 4.7MB file). Most text falls through to
`_extract_verses` Strategy 3, the paragraph fallback, which numbers paragraphs sequentially
`1..N`. Those indices are then rendered as verse numbers in citations. A citation like
`[MB.4.2005]` observed in the source is a proofing date ("January 2005") captured as a verse
number.

**6. Actual parva coverage** (by content, not filename): 12 of 18 present — Adi, Sabha, Vana,
Karna, Shalya, Sauptika, Stri, Anusasana, Ashvamedha, Asramavasika, Mausala, Mahaprasthanika.
**Missing: Virata (4), Udyoga (5), Bhishma (6), Drona (7), Shanti (12), Svargarohana (18).**
Bhishma Parva's absence is notable — it contains the Bhagavad Gita and the opening of the war;
Drona Parva contains Abhimanyu's death, a story children commonly ask about.

**7. The Bhagavad Gita is clean.** 18 files, correct chapter-to-content alignment, Edwin Arnold's
*Song Celestial* verse translation. This is the one book whose citations can currently be
trusted, and (not coincidentally) the one the schema defaults new students to.

**Implication for the "optimize retrieval" question:** the corpus is ~2.3M words today and would
be well under ~50k chunks even at full coverage — a size Qdrant serves from RAM in single-digit
milliseconds. Retrieval quality problems here are caused by corrupt provenance, missing books,
and prose-fallback chunking, not by scale or by the hybrid-retrieval algorithm. Fix the data
before changing the retrieval architecture.

> **STATUS 2026-08-23: §2.8 is FIXED.** The corpus was rebuilt from verified sources (18/18
> parvas, 6/6 available kandas, 18/18 Gita chapters), citations now use real section numbers,
> a validation gate blocks both original failure modes, and 9,676 chunks are live in Qdrant
> Cloud. See `PROGRESS.md` Phase 6. The diagnosis below is retained as the historical record of
> what went wrong and why.

### 2.9 Live-credential findings — BLOCKERS (verified 2026-08-23 against real services)

Found by actually connecting to the production services with real credentials, not by reading
code. All three would have broken the app in production.

**1. `sarvam-m` is deprecated — the app could not answer a single question.** The API now
returns `400: Model 'sarvam-m' has been deprecated`. Only `sarvam-105b` and
`sarvam-105b-conversations` are live. Worse, `rag/pipeline.py`'s model whitelist *fell back to*
`sarvam-m` for any unrecognized model, so a misconfiguration silently pointed at a dead model.
Fixed: `LIVE_SARVAM_MODELS`/`DEFAULT_SARVAM_MODEL` constants in `rag/pipeline.py`, default
changed in `api/config.py`.

**2. `sarvam-105b` is a reasoning model and is the wrong choice here.** Measured: it spent
**1228 completion tokens** of hidden `reasoning_content` to produce a 153-character answer, and
returns **empty** `content` under this app's `groq_max_tokens` cap (1500) — i.e. silently blank
answers to children. `sarvam-105b-conversations` was verified working: correct Telugu script
output, 15 streaming chunks, 0.6-0.9s latency, no reasoning-token burn. That is now the default.

**3. `.env` duplicate-key bug silently disabled the Sarvam key.** `.env_1.example` declares
`SARVAM_API_KEY` twice (line 11 real, line 41 a `****` placeholder). dotenv lets the **last**
declaration win, so any `.env` copied from the template resolves the key to the 4-character
placeholder — breaking LLM, STT, and TTS at once. Fixed in `.env_1.example` (duplicate removed,
warning comment added) and in the user's live `.env`.

**Verified working after fixes** (live calls): Qdrant Cloud reachable, MongoDB Atlas ping OK,
Sarvam generation + streaming + local embeddings all functional through the app's own
`GroqClient` code path.

**Minor, not fixed:** streamed output occasionally lacks a space at a chunk boundary
(observed `"follower ofLord Rama"`), and a stream may begin with a leading newline. Cosmetic;
could originate model-side or in `_strip_think`'s buffering. Worth a look if it shows up in the UI.

### 2.10 Performance findings from live measurement (2026-08-23) — FIXED

Three issues found only by running the real stack end-to-end; every unit/route test passed
while all three were broken.

1. **`GZipMiddleware` silently defeated SSE streaming.** It buffers until `minimum_size`
   (1000 bytes) before deciding whether to compress, so the whole answer was delivered in one
   burst at the end. With `Accept-Encoding: gzip` (every browser) all chunks arrived at 11.2s
   with **0.0s spread**; with `identity`, first token at 2.6s and a 5.9s spread. Streaming had
   never worked in a browser. Fixed via `StreamAwareGZipMiddleware` (`api/main.py`) — SSE paths
   bypass compression, everything else still gzips. First token 13.0s → 2.7s end-to-end.
   `TestClient` does not negotiate gzip like a browser, which is exactly why the route tests
   missed it.
2. **BM25 cold build cost ~90s on every process start**, scrolling all 9,676 chunks out of
   Qdrant Cloud — and being in-process, every worker paid it independently (`--workers 4` = 4×
   time and RAM). Fixed by persisting the index to `data/.cache/`, keyed on collection + chunk
   count so it self-invalidates after re-ingest. 89.0s → 2.4s; real server startup 6s.
3. **Answer length/token budget mismatch.** The Guru prompt says "maximum 3 sentences" while
   `groq_max_tokens` was 1500, yielding ~350-token, 15-25s answers. Lowered to 400.

**Measured latency profile after fixes:** retrieval ~0.3s warm, LLM TTFT 0.4-0.6s, first token
to browser ~2.5-2.7s, full answer ~8-9s, repeat question (cache hit) ~0.4s.

---

## 3. Phased execution plan

Each phase below is intended as one focused follow-up pass. **Before starting any phase,
re-read the cited files** — this audit is a snapshot from 2026-08-16 and code may have moved.
Check `PROGRESS.md` for current status first.

### Phase 1 — Backend correctness & wiring
Goal: make the app actually do what the README says it does.
- Route all chat traffic (`/guru/ask`, `/guru/ask/stream`) through one real pipeline that
  restores: scope guard, faithfulness check, score/streak updates, and pronunciation-log
  persistence. Resolve the `rag/pipeline.py` vs. `api/routes/guru.py` duplication — either make
  the route call `GyanadevaRAGPipeline.answer()` directly, or fold its logic into `_prepare()`
  properly; don't leave two drifting implementations.
- Fix CORS to read `settings.cors_origin_list` (`api/main.py:26-27`).
- Fix the TTS 500-char truncation (`api/routes/audio.py:50`) — use `SarvamTTS`'s existing
  chunking instead.
- Fix `/health/ready` — pool/reuse clients instead of creating fresh ones per call, fix the `s`
  scoping bug, and stop leaking raw exception text publicly.
- Consolidate the three `AsyncMongoStore` singletons into one client on `app.state`, opened and
  closed via `lifespan`.
- Warm the embedding model and BM25 index in `lifespan()` instead of on first request.
- Resolve the default-TTS-voice inconsistency (`aditya` vs `amelia` vs README table) to one
  source of truth.
- Remove or safety-guard `tst.py`; prune unused deps from `requirements.txt`.

### Phase 2 — Security & performance hardening
- Make LLM/embedding/Qdrant calls non-blocking: either switch to `AsyncOpenAI` +
  `AsyncQdrantClient`, or wrap the sync calls in `asyncio.to_thread`.
- Add rate limiting on `/auth/*` and `/api/v1/guru/ask*` (e.g. `slowapi` or a simple
  token-bucket dependency).
- Add `max_length` validation on `AskRequest.question` and similar unbounded inputs.
- Add a response cache (exact-match at minimum) for repeated questions to cut LLM cost.
- Add structured logging with request correlation IDs; stop logging PII in plaintext.
- Add a runtime check that rejects the known placeholder `JWT_SECRET_KEY`.

### Phase 3 — Frontend redesign
Target confirmed with user: **bright, playful, child-friendly** — not a polish of the current
dark/gold theme.
- Introduce Tailwind CSS + a design-tokens file (palette, spacing, radii, type scale) and
  `framer-motion` for animation.
- New palette: warm, high-contrast, playful colors appropriate for ages 6-15, while keeping the
  Indian-epic cultural framing (not the somber/luxury treatment it has today).
- Build a shared `Layout`/`Header` component — the 4 pages currently each duplicate their own
  header markup.
- Real accessibility: `aria-label`s on all icon-only buttons, alt text, visible focus states,
  keyboard support for the voice-record button (currently mouse/touch-only), adequate contrast,
  `prefers-reduced-motion` handling for all new animation.
- Performance: `React.lazy` route-level code-splitting, memoize the chat message list
  (`React.memo`/`useMemo`) so streaming doesn't re-render the whole list per token, a shared
  data context (or React Query) so Dashboard/Progress don't refetch identical data on every
  mount.
- Replace blocking `alert()` calls with in-app toast/error UI; give Dashboard/Progress a real
  "network error" state instead of silently redirecting to `/login` on any fetch failure.
- Delete or actually use the 456KB of dead image assets in `public/`.
- Add ESLint + Prettier + `vitest`/`@testing-library/react` scaffolding.

### Phase 4 — New features (bounded set)
Not the full roadmap — see `FEATURES.md` for the complete prioritized list. This phase covers
the high-value subset the user asked to actually build:
- Quiz/assessment mode (multiple-choice questions generated from verse chunks).
- Working badges/achievements UI, wired to the now-real scoring system from Phase 1.
- A parent/progress-summary view (read-only summary of a student's learning, not full
  parent-account infrastructure — that's roadmap).

### Phase 5 — Testing, CI, observability
- Route-level integration tests (`TestClient`) for auth, guru ask/stream, audio, profile,
  health.
- Unit tests for `rag/pipeline.py` and `rag/retriever.py` (dense/BM25 merge logic).
- A basic concurrency/load test that would have caught the blocking-call issue.
- GitHub Actions CI: lint + typecheck + test, for both backend and frontend.
- Basic latency/metrics surfacing (the `latency_ms` field already exists in
  `GyanadevaResponse` but is never populated on the live route — wire it up).

---

*Last updated: 2026-08-16 (initial audit).*
