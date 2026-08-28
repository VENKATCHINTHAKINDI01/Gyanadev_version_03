# GyanaDev — Feature Inventory & Roadmap

Snapshot date: 2026-08-16, updated 2026-08-23 after Phases 1-4 landed (see `PROGRESS.md` for
full detail on each). Cross-reference `PROGRESS.md` for current phase status before trusting
anything below as still accurate.

## Built & working today

- **Auth** — register/login/JWT session (`auth/`), 7-day tokens, rate-limited
  (3/min register, 5/min login as of Phase 2), placeholder/weak JWT secrets rejected at startup.
- **Multilingual detection** — script-range + `langdetect` fallback, 22 Indian languages
  (`multilingual/sarvam.py`), with a single consistent default-voice-per-language table.
- **Voice I/O** — STT (Sarvam Saaras v3) and TTS (Sarvam Bulbul v3, no longer truncated to 500
  chars as of Phase 1), separate `/transcribe` and `/speak` endpoints (`api/routes/audio.py`).
- **Hybrid retrieval** — dense Qdrant search + local BM25, alpha-weighted merge
  (`rag/retriever.py`), embedding model + BM25 index warmed at startup (Phase 1), retrieval
  offloaded via `asyncio.to_thread` so it no longer blocks the event loop (Phase 2).
- **Verse-aware ingestion pipeline** — chunking with `[BOOK.chapter.verse]`-style citations,
  checkpointed local embedding (`ingestion/`).
- **Session/chat history persistence** — MongoDB-backed, session resume across visits, single
  shared Mongo client via `app.state` (Phase 1) (`memory/session_manager.py`).
- **Guru prompt construction** — teaching-level-aware system prompt, student-context injection,
  non-blocking async generation (Phase 2) (`guru/teacher.py`).
- **The full safety/scoring pipeline now actually runs in production** (Phase 1) — scope guard,
  faithfulness check, knowledge/enthusiasm score updates, and persisted pronunciation-error
  logging all fire on every real chat turn via `rag/pipeline.py::answer()`/`answer_stream()`.
- **Response caching** — repeated questions from the same student skip regeneration entirely
  (Phase 2, `rag/cache.py`).
- **Quiz / assessment mode** — `GET/POST /api/v1/quiz/*` (Phase 4 backend) + `QuizPage.tsx`
  (Phase 4 frontend): template-based multiple-choice questions generated from indexed verse
  metadata, graded server-side, feeds a modest knowledge-score bump.
- **Badges / gamification** — `GET /api/v1/student/badges` (Phase 4 backend) + a badges grid on
  `ProgressPage.tsx` (Phase 4 frontend): 9 fixed badges computed from existing score/streak/quiz
  data, no separate badges collection needed.
- **Parent progress-summary view** — `GET /api/v1/student/summary` (Phase 4 backend) +
  `ParentSummaryPage.tsx` (Phase 4 frontend): read-only, calmer-toned report page bundling
  profile + progress + badges.
- **Rate limiting, request correlation IDs, and input length caps** across auth and chat
  endpoints (Phase 2).
- **Bright, playful, accessible frontend** (Phase 3): Tailwind design-token system, `framer-motion`
  animation (all `prefers-reduced-motion`-aware), shared `Header`/`Layout`, keyboard-operable
  voice recorder, route-level code-splitting, shared profile/progress data cache, in-app
  toast/error states replacing `alert()`/silent redirects.

## Roadmap (not yet built)

Prioritized for a real-world, child-facing product. P0 = needed for a trustworthy production
launch, P1 = strong value-add, P2 = nice-to-have / longer-term.

| Priority | Feature | Why |
|---|---|---|
| P0 | Data retention / account-deletion / parental-consent flow | Product collects a child's name, email, age with no deletion/export path — relevant under India's DPDP Act 2023 |
| P0 | Content moderation on user input | Nothing scrubs profanity/self-harm language before it hits the LLM prompt and gets logged |
| P0 | CI pipeline (lint + test on every change) | None exists today; nothing currently gates regressions — **planned for Phase 5** |
| P1 | Admin/moderation console | No way to view flagged conversations, low-faithfulness answers, or manage accounts outside direct DB access |
| P1 | Metrics/latency surfacing beyond request-ID logs | `latency_ms` exists on `GyanadevaResponse` but a full metrics story (dashboards, alerting) doesn't — **partially planned for Phase 5** |
| P2 | Combined voice pipeline endpoint (`POST /api/v1/audio/ask`) | README already documents this; frontend currently does STT→ask→TTS as 3 round trips |
| P2 | Full parent-account infrastructure (linked accounts, notifications) | Beyond the read-only summary view shipped in Phase 4 |
| P2 | Containerization (`Dockerfile`) | README references `docker build` but no Dockerfile exists in the repo |
| P2 | Offline support | Voice-heavy kids' app could benefit from installable/offline behavior |
| P2 | Multi-tenant / school accounts, teacher console | Larger product surface, no current schema support |
| P2 | Content-coverage expansion + admin ingestion trigger | Only 4/18 Mahabharata parvas, 1/7 Ramayana kandas currently ingested; no API to trigger re-ingestion, only CLI |
| P2 | Redis-backed cache/rate-limiter | Current in-process `TTLCache` and slowapi limiter are per-process — fine for single-worker, won't share state in a multi-worker deployment |

## Content coverage — ✅ REBUILT 2026-08-23 (was corrupted; see `IMPLEMENTATION.md` §2.8)

The corpus was rebuilt from verified Gutenberg sources after the §2.8 audit found it
structurally corrupted (wrong Gutenberg IDs had pulled in a romance novel and a WWI magazine as
"Mahabharata"). Current state, content-verified (not filename-verified):

- **Bhagavad Gita: 18/18 chapters**, ~152KB. Edwin Arnold translation. Untouched by the rebuild
  (it was always correct).
- **Mahabharata: 18/18 parvas**, ~14MB, split from Gutenberg volumes `15474-15477` by real
  in-text `BOOK n` / `SECTION n` headers. Previously-missing Virata, Udyoga, **Bhishma**, and
  **Drona** Parvas are now present — Bhishma Parva carries the Gita's prose rendering (21
  in-text references) and Drona Parva has Abhimanyu's death (51 mentions).
- **Ramayana: 6/6 available kandas** (Books I-VI), ~2.2MB, Griffith translation, split by real
  `BOOK`/`Canto` headers. **Uttara Kanda (VII) is genuinely not in this Gutenberg edition** and
  is deliberately NOT fabricated — the prep script warns about this on every run.
- **Citations now use real section/canto numbers** from the source text — `[MB.6.24]` =
  Bhishma Parva, Section 24 — not the fabricated paragraph indices the old pipeline produced.
- **Contamination: zero.** Verified no occurrences of Rinehart / European War / Grumpy Weasel /
  Dream Psychology / Lucy Maud / Atlantic Monthly anywhere in `data/sources/`.
- **Scholarly apparatus stripped** (2026-08-23): Griffith's ADDITIONAL NOTES and INDEX OF
  PRINCIPAL NAMES had been swept into Yuddha Kanda canto 130 (2,023 paragraphs of bibliography
  cited to children as verse). `prepare_data.py` now strips it; canto 130 is 38 real paragraphs.
- **Character tagging fixed for the Ramayana** (2026-08-23): Griffith's diacritics and dropped
  final 'a' ("Hanumán", "Rávaṇ", "Lakshmaṇ") meant **0 of 1,656 chunks were tagged "Hanuman"**
  despite 135 mentions — nearly every `characters` payload was empty. Now 206 chunks are tagged
  Hanuman and payloads carry real casts. This had also silently broken the quiz's "character"
  question type for the Ramayana.
- **Sources replaced for Gita + Ramayana (2026-08-28)** — both were 19th-century verse
  translations (Edwin Arnold; Griffith's rhyming, diacritic-heavy Ramayana) that neither a child
  nor the embedding model could match against plain-English queries. Now:
  - **Gita** → [`gita/gita`](https://github.com/gita/gita) (**Unlicense**), Shri Purohit Swami's
    modern prose, all 700 verses. `[BG.2.47]` is now a real verse citation, not an approximation.
  - **Ramayana** → [`Ashutosh-Vijay/Valmiki_Ramayan_Dataset`](https://github.com/Ashutosh-Vijay/Valmiki_Ramayan_Dataset)
    (**MIT**), 23,286 shlokas, **all 7 kandas including Uttara Kanda** (previously absent).
  - **Mahabharata stays on Ganguli** — [Itihasa](https://github.com/rahular/itihasa)/Dutt was
    evaluated and rejected (randomized train/test splits destroy narrative order, no license
    file, documented verse misalignment).
- **Live production corpus: 10,939 chunks** — Mahabharata 7,597, Ramayana 3,217, Gita 125.
  Retrieval eval on this corpus: **14/14 in top-5, 13 at rank 0**.

A **validation gate** in `ingestion/ingest.py` now blocks both original failure modes at ingest
time (verified working): a file whose embedded labels disagree with its filename, and a file
lacking book-appropriate character vocabulary.

**Content policy — DECIDED 2026-08-23: teach the epics in full, no corpus filtering.** The
restored parvas include Sauptika (night massacre of sleeping warriors), Stri (widows' grief over
the dead), and dense battle description across Bhishma/Drona/Karna/Shalya. The product owner's
explicit decision is that children should learn the epics completely, as they are traditionally
taught in India. Age-appropriateness is handled by the **Guru's framing and teaching level**
(`guru/teacher.py`), not by censoring source text. Do not add a content filter over the corpus.

Note this narrows — but does not remove — the separate P0 "content moderation" roadmap item
below, which is about scrubbing *user input* (profanity, self-harm language a child might type)
before it reaches the LLM and gets logged. That remains open and is a different concern.

---

*Last updated: 2026-08-16 (initial audit).*
