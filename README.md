<div align="center">

# 🕉️ GyanaDev

### An AI Guru for the Hindu epics — Mahabharata, Ramayana & Bhagavad Gita

**A multilingual, retrieval-grounded teaching assistant for children aged 6–15. Every answer is
drawn from public-domain scripture and cited to chapter and verse.**

[![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-green?logo=fastapi)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-18-61dafb?logo=react)](https://react.dev)
[![Qdrant](https://img.shields.io/badge/VectorDB-Qdrant-red)](https://qdrant.tech)
[![Sarvam AI](https://img.shields.io/badge/LLM-sarvam--105b-orange)](https://sarvam.ai)

</div>

---

## Table of contents

1. [What this is](#what-this-is)
2. [Screenshots](#screenshots)
3. [How it works](#how-it-works)
4. [Tech stack](#tech-stack)
5. [Quick start](#quick-start)
6. [Configuration](#configuration)
7. [The corpus](#the-corpus)
8. [Retrieval pipeline](#retrieval-pipeline)
9. [Safety & grounding](#safety--grounding)
10. [Multilingual & voice](#multilingual--voice)
11. [API reference](#api-reference)
12. [Frontend](#frontend)
13. [Project layout](#project-layout)
14. [Testing](#testing)
15. [Operations](#operations)
16. [Known limitations](#known-limitations)
17. [Documentation map](#documentation-map)

---

## What this is

GyanaDev answers a child's questions about the Hindu epics using **only** passages retrieved
from a verified corpus of public-domain translations. It does not answer from model memory.

**Design constraints that shape everything:**

- **The audience is children.** Copy, error messages, UI, and pacing are built for ages 6–15.
- **Answers must be traceable.** Every response is grounded in retrieved passages and cited.
- **Indian languages are first-class**, not a translation layer bolted on afterwards.

**What it does today**

| Capability | Status |
|---|---|
| Grounded Q&A over all three epics, with verse citations | ✅ |
| 14 languages, answered natively (not translated) | ✅ |
| Voice in (speech→text) and out (text→speech), selectable voice | ✅ |
| Multi-turn conversation with pronoun/follow-up resolution | ✅ |
| Per-student memory, streaks, knowledge/enthusiasm scores | ✅ |
| Quiz mode generated from indexed verses | ✅ |
| Badges and a read-only parent summary | ✅ |
| Scope guard, faithfulness check, rate limiting | ✅ |

---

## Screenshots

### 📊 Student Dashboard
Personalised welcome, divine attributes (knowledge, enthusiasm, pronunciation scores), and scripture exploration.

![Student Dashboard](screenshots/dashboard_welcome.png)

### 💬 Guruji's Study — English
Grounded Q&A with the AI Guru. Here, a child asks *"Why did Arjuna hesitate on Kurukshetra?"* and receives a warm, scripture-backed answer.

![English Chat — Arjuna's Hesitation](screenshots/chat_english_arjuna.png)

### 🌐 Multilingual — Telugu
The same Guru answers natively in Telugu with verse citations and Listen/Copy actions — no translation layer.

![Telugu Chat — Abhimanyu](screenshots/chat_telugu_abhimanyu.png)

### 👨‍👩‍👧 Parent Summary
Read-only analytics dashboard showing the child's study streak, interactive sessions, pedagogical level, and competency scores.

![Parent Summary](screenshots/parent_summary.png)

---

## How it works

```
Child asks a question (typed, or spoken → Saaras STT)
        │
        ▼
┌───────────────────────────────────────────────────────────────┐
│ 1. Language resolution      script detection, or explicit      │
│ 2. Scope guard              off-topic questions never reach    │
│                             the LLM (saves cost + drift)       │
│ 3. Follow-up expansion      "why did HE hesitate?" is rewritten│
│                             with recent turns — retrieval only │
│ 4. Hybrid retrieval         dense (MiniLM/Qdrant) + BM25,      │
│                             merged α·dense + (1−α)·bm25        │
│ 5. Character boost          chunks tagged with a character     │
│                             named in the question are lifted   │
│ 6. Prompt assembly          student profile + teaching level    │
│                             + top-k passages + conversation     │
│ 7. Generation               sarvam-105b-conversations, streamed │
│ 8. Faithfulness check       ungrounded answers are replaced     │
│ 9. Persist                  history, scores, streak, pronun-    │
│                             ciation log                         │
└───────────────────────────────────────────────────────────────┘
        │
        ▼
Streamed answer + citations  (optionally spoken via Bulbul TTS)
```

**Measured latency** (production stack, warm): retrieval ~0.3 s · first token ~2 s ·
full answer ~8–9 s · repeat question ~0.4 s (cached).

---

## Tech stack

| Layer | Choice | Why |
|---|---|---|
| API | FastAPI + Uvicorn | async, OpenAPI out of the box |
| LLM | **sarvam-105b-conversations** (Sarvam, OpenAI-compatible) | answers natively in Indian languages |
| Embeddings | `all-MiniLM-L6-v2`, **run locally** | 384-dim, no per-query embedding cost |
| Vector DB | Qdrant Cloud | payload filtering + keyword indexes |
| Keyword search | `rank-bm25`, in-process | complements dense retrieval |
| Memory | MongoDB Atlas (Motor) | student profiles, history, quiz attempts |
| Voice | Sarvam Saaras v3 (STT), Bulbul v3 (TTS) | Indian-language speech |
| Rate limiting | slowapi | per-IP throttling |
| Frontend | React 18 + Vite 5 + TypeScript + Tailwind | — |
| Animation | framer-motion (reduced-motion aware) | — |

> **Naming quirk:** the `groq_client/` package does **not** talk to Groq. It wraps the `openai`
> SDK pointed at Sarvam's OpenAI-compatible endpoint. The name is historical; `settings.groq_*`
> fields are aliases for the Sarvam ones.

---

## Quick start

**Prerequisites:** Python 3.12 (3.9 works but is not the target), Node 20+, and accounts for
Sarvam AI, Qdrant Cloud, and MongoDB Atlas.

```bash
# 1. Backend setup
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. Credentials
cp .env_1.example .env      # then fill in real values — see Configuration

# 3. Build the corpus (downloads + validates ~19MB of public-domain texts)
.venv/bin/python scripts/prepare_data.py --all

# 4. Embed and index it (~10 min; resumable if the network drops)
.venv/bin/python -m ingestion.ingest --all

# 5. Run the API
.venv/bin/python -m uvicorn api.main:app --host 127.0.0.1 --port 8000

# 6. Run the frontend (separate terminal from repo root)
cd ../frontend && npm install && npm run dev
```

Open **http://localhost:3000**. Check health at `http://127.0.0.1:8000/ready`; interactive API
docs at `/docs`.

> **Startup takes ~6 s** because the BM25 index loads from `data/.cache/`. The *first* start
> after an ingest rebuilds it (~90 s) — that happens once per corpus change.

> **Changing `SARVAM_API_KEY` requires a backend restart.** The LLM client is constructed once
> at startup, so editing `.env` alone will not take effect.

---

## Configuration

All settings load from `.env` via pydantic-settings (`api/config.py`).

| Variable | Default | Notes |
|---|---|---|
| `SARVAM_API_KEY` | — | One key covers LLM, STT and TTS. **Declare it once** — dotenv lets the last declaration win, and a duplicate silently overrides the real key. |
| `GROQ_LLM_MODEL` | `sarvam-105b-conversations` | Alias field. `sarvam-m`/`sarvam-30b` are **deprecated**. Avoid plain `sarvam-105b`: it is a reasoning model that spends ~1200 hidden tokens per answer and returns empty content under this token cap. |
| `GROQ_MAX_TOKENS` | `400` | Deliberately low — the Guru is told to answer in a few sentences; 1500 produced 15–25 s replies. |
| `QDRANT_URL` / `QDRANT_API_KEY` | — | Include the port, e.g. `https://<cluster>.qdrant.io:6333`. |
| `MONGODB_URI` / `MONGODB_DB` | — / `gyanadeva` | |
| `JWT_SECRET_KEY` | — | Rejected at startup if it is the example placeholder or under 32 chars. Generate: `python -c "import secrets; print(secrets.token_hex(32))"` |
| `CORS_ORIGINS` | `*` | Comma-separated. **Restrict before production.** |
| `TOP_K_RETRIEVAL` / `TOP_K_RERANK` | `20` / `5` | Candidates fetched vs. passages sent to the LLM. |
| `HYBRID_ALPHA` | `0.6` | Weight of dense vs. BM25. |
| `MIN_FAITHFULNESS_SCORE` | `0.5` | Below this, the answer is replaced with a safe fallback. |

---

## The corpus

Built by `scripts/prepare_data.py`, embedded by `ingestion/ingest.py`.
**Live size: ~11,100 chunks.**

| Book | Source | Licence | Coverage |
|---|---|---|---|
| **Bhagavad Gita** | [`gita/gita`](https://github.com/gita/gita) — Shri Purohit Swami | Unlicense | 700 verses, 18 chapters |
| **Ramayana** | [`Valmiki_Ramayan_Dataset`](https://github.com/Ashutosh-Vijay/Valmiki_Ramayan_Dataset) | MIT | 23,286 shlokas, **all 7 kandas** |
| **Mahabharata** | Kisari Mohan Ganguli (1883–96), Project Gutenberg vols. 15474–15477 | Public domain | **all 18 parvas** |

**Why these sources.** The Gita and Ramayana were previously 19th-century verse translations
(Edwin Arnold; Griffith's rhyming, diacritic-heavy Ramayana). Beyond being unreadable for a
child, they actively broke retrieval: a child types *"war"* and *"monkey"* while the text says
*"yuddha"* and *"Vánar"*, so neither lexical nor semantic matching landed. The modern prose
sources are plain-ASCII and verse-structured, which also makes `BG.2.47` a **real** verse
citation rather than a paragraph approximation.

Ganguli remains the Mahabharata source because it is the only complete public-domain English
translation. [Itihasa](https://github.com/rahular/itihasa) (Dutt 1895) was evaluated and
rejected: its published data is randomised train/test splits, which destroys narrative order.

### Ingestion safety

`prepare_data.py` derives every section from **in-text headers**, never from filenames, and
`ingestion/ingest.py` enforces a validation gate that aborts a file when:

1. its embedded `[BOOK.x.y]` labels disagree with its filename, or
2. it lacks book-appropriate character vocabulary.

This exists because it has already gone wrong: a hardcoded ID map once pointed "Adi Parva" at a
1919 romance novel, which was served to children as scripture with confident citations for
months. **Never trust a source-ID map without fetching it and reading the title.**

---

## Retrieval pipeline

**Hybrid.** Dense search (Qdrant, 384-dim MiniLM) runs across all books with no pre-filter, so
a question is never trapped in the wrong book. BM25 runs over the full corpus in-process.
Scores merge as `α·dense + (1−α)·bm25`.

**Character-aware boost.** Character names in the question are matched against the chunker's
registry (word-boundary matched, so "Rama" does not fire on "Ramayana"). Chunks tagged with
those characters get an extra filtered fetch plus a 1.35× boost. This exists because the
Mahabharata outweighs the Ramayana ~2:1 in chunks and generic "list of names" passages
otherwise outranked the character's own book.

**Section glosses.** Every chunk's embedded text is prefixed with its section title *and an
English gloss* — Gita chapter 1 is `Arjuna Visada Yoga`, which means *Arjuna's despondency*.
Without the gloss, "why did Arjuna hesitate?" matched nothing in the Gita (1% of the corpus)
and returned Mahabharata battle scenes instead.

**Follow-up expansion.** A question that is short and leans on a pronoun ("why did *he*
hesitate?") is expanded with the last two user turns — **for retrieval only**, never into the
prompt. Without it, "was he still afraid?" retrieved passages about an unrelated character.

**Caching.** Repeated questions are served from a 30-minute in-process TTL cache, keyed
per-student (the prompt personalises answers, so a global cache could leak one child's name
into another's answer). Follow-ups bypass the cache entirely, since "what happened next?" means
something different at each point in a conversation.

---

## Safety & grounding

| Layer | Mechanism |
|---|---|
| **Scope guard** | Off-topic questions are refused before any LLM call. |
| **Context-only generation** | The prompt forbids using model knowledge. |
| **Faithfulness check** | The answer's proper nouns and numbers must appear in the retrieved context; otherwise it is replaced with a localised fallback. |
| **Rate limiting** | `/auth/register` 3/min · `/auth/login` 5/min · `/guru/ask*` 20/min · `/quiz/{book}` 10/min. |
| **Input caps** | Questions ≤1000 chars, TTS text ≤4000, passwords ≤128. |
| **Secret hygiene** | Placeholder/short `JWT_SECRET_KEY` rejected at startup; auth logs `student_id`, never name or email. |

The faithfulness check grades **factual tokens** (proper nouns, numbers) rather than every word.
Plain word-overlap punished the Guru for doing its job — it is instructed to explain warmly to
children, and that phrasing does not appear in 1880s scripture, so *better* answers scored
*worse*.

**Content policy:** the epics are taught in full. Passages are not filtered for battle or grief
content; age-appropriateness is handled by the Guru's framing and teaching level, not by
censoring the corpus.

---

## Multilingual & voice

**14 languages:** Hindi, Telugu, Tamil, Kannada, Malayalam, Marathi, Bengali, Gujarati,
Punjabi, Odia, Assamese, Sanskrit, Urdu, English. The LLM answers natively — there is no
translation step. Fallback and out-of-scope messages are localised too, so a child never gets a
sudden English sentence.

Conversation history is filtered to the current language before it reaches the model: prior
turns act as few-shot examples, and several English exchanges will otherwise outvote a single
"answer in Telugu" instruction.

**Voice.** Saaras v3 for speech→text, Bulbul v3 for text→speech. A child can choose Guruji's
voice from a curated set (4 male, 4 female) via `GET /api/v1/audio/voices`; the default is male
(`anand`). Unknown or retired speaker names degrade to a valid default rather than failing the
request — Sarvam has retired speakers before, which silently killed voice output entirely.

---

## API reference

All `/api/v1/*` routes require `Authorization: Bearer <jwt>`.

**Auth** — `POST /auth/register` · `POST /auth/login` · `GET /auth/me`

**Guru**
- `POST /api/v1/guru/ask` → `{answer, language, sources[], is_grounded, latency_ms}`
- `POST /api/v1/guru/ask/stream` → SSE. Each event is `data: <JSON-encoded string>`, ending
  with `data: [DONE]` (or `[ERROR]`). **Chunks are JSON-encoded** because a raw newline inside a
  chunk breaks SSE framing and silently truncates the answer. This path bypasses gzip for the
  same reason — compression buffers the stream and defeats streaming entirely.
- `GET /api/v1/guru/welcome`

**Audio** — `POST /api/v1/audio/transcribe` (multipart) · `POST /api/v1/audio/speak` (form →
`audio/wav`) · `GET /api/v1/audio/voices`

**Student** — `GET /api/v1/student/{profile,progress,pronunciation,badges,summary}` ·
`PATCH /api/v1/student/preferences`

**Quiz** — `GET /api/v1/quiz/{book}?count=1..10` · `POST /api/v1/quiz/submit`
Correct answers are held server-side and never sent to the client.

**Health** — `GET /` · `GET /ready` (Qdrant, MongoDB, Sarvam key; sanitised errors)

Full interactive schema at `/docs`.

---

## Frontend

React 18 + Vite 5 + TypeScript, Tailwind design tokens, framer-motion. Dev server runs on
**port 3000** (`vite.config.ts`), and the app calls the API directly, so `CORS_ORIGINS` must
include that origin.

- Route-level code splitting via `React.lazy`
- Shared data context so pages don't refetch the same profile/progress
- Memoised chat messages so streaming doesn't re-render the whole list per token
- In-app toasts and retryable error states (no `alert()`, no silent redirects)
- Accessibility: aria labels, visible focus, keyboard-operable voice recorder,
  `prefers-reduced-motion` honoured

```bash
cd frontend
npm run dev | build | preview | lint | typecheck | test
```

---

## Project layout

```
api/            FastAPI app, routes, config, rate limiter
auth/           registration, login, JWT, bcrypt
db/             Mongo (sync + async) and Qdrant clients, schemas
rag/            pipeline, hybrid retriever, guardrails, answer cache
guru/           system prompt and teaching-level behaviour
groq_client/    Sarvam client (OpenAI-compatible) + local embeddings
ingestion/      chunker, embedder, ingest CLI + validation gate
memory/         session manager, pronunciation coach
multilingual/   language detection, STT, TTS, voice registry
scripts/        prepare_data.py — download, split, label the corpus
data/sources/   the corpus (tracked; regenerable)
tests/          unit, route-level, retriever, concurrency
frontend/       React app
```

---

## Testing

```bash
.venv/bin/python -m pytest tests/ -q     # backend
cd frontend && npm run test              # frontend
```

Coverage includes route-level integration tests against the real app (external services mocked
at the client boundary), retriever merge/ranking, pipeline branches (scope guard, faithfulness
pass/fail, cache), and a concurrency regression test that would catch a return to blocking I/O.

**Current baseline: 109 passed, 4 failed.** The four are stale assertions against intentionally
changed code (`pwd_context` was replaced by direct `bcrypt`; three check prompt wording that has
since been rewritten). CI runs backend and frontend jobs on push and PR
(`.github/workflows/ci.yml`).

---

## Operations

**Re-ingesting after a corpus change**

```bash
.venv/bin/python scripts/prepare_data.py --all
rm -f data/checkpoints/embedded_ids.json data/.cache/*.pkl   # ← required
.venv/bin/python -m ingestion.ingest --all                   # re-run if it times out
```

Deleting the checkpoint is **not optional** when points were removed from Qdrant: the embedder
dedupes against it, and a stale checkpoint makes re-ingest silently report
*"All chunks already embedded"* while writing nothing.

Qdrant Cloud write timeouts during large ingests are normal; the run is idempotent, so re-run
until the count stops changing.

**Before deploying**
- [ ] Restrict `CORS_ORIGINS` to real origins
- [ ] Generate a fresh `JWT_SECRET_KEY`
- [ ] `uvicorn --workers N` — note the BM25 index and answer cache are per-process, so each
      worker holds its own copy (~95 MB) unless moved to shared storage
- [ ] Serve the frontend build (`npm run build`) behind a CDN or static host

---

## Known limitations

Tracked in detail in `PROGRESS.md` and `FEATURES.md`.

- **Sources panel ordering** — it lists retrieved chunks in retrieval order, so a reply may cite
  a Gita chapter in its text while the panel shows a Mahabharata passage.
- **Name transliteration** — in non-English replies the child's name is rendered into the target
  script.
- **Per-process state** — BM25 index, answer cache and rate-limit counters are in-process; a
  multi-worker deployment needs Redis or equivalent.
- **No parental-consent or data-deletion flow** — the product collects a child's name, email and
  age. This matters under India's DPDP Act 2023 and is an open P0.
- **No moderation of user input** — a child's typed text reaches the LLM and the logs unscrubbed.
- **Uttara Kanda** is present, but the Ramayana dataset is community-maintained; ~0.02% of rows
  lose trailing footnote text during cleaning.

---

## Documentation map

| File | Purpose |
|---|---|
| `README.md` | this file — what the system is and how to run it |
| `IMPLEMENTATION.md` | technical audit, architecture findings, phased plan |
| `FEATURES.md` | what is built vs. roadmap, with priorities |
| `PROGRESS.md` | dated change log — **the source of truth for current state** |
| `CLAUDE.md` | conventions and gotchas for contributors and AI agents |

---

<div align="center">

Built for children who deserve a patient teacher in their own language.

</div>
