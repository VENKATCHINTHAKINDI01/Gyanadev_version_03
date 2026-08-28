# CLAUDE.md

Instructions for Claude Code (and subagents) working in this repository.

## What this project is

GyanaDev is a FastAPI + RAG system teaching Hindu epics (Bhagavad Gita, Mahabharata, Ramayana)
to children aged 6-15 in 22 Indian languages, with voice I/O. Backend: FastAPI + MongoDB Atlas
+ Qdrant + Sarvam-M LLM. Frontend: React + Vite + TypeScript. Full narrative description is in
`README.md` — read this file first for conventions, then `README.md` for product detail.

**Target audience is children.** Every decision — copy tone, error messages, UI design, safety
guardrails — should be made with that constraint in mind, not treated as an afterthought.

## Required reading before you touch code

- `IMPLEMENTATION.md` — technical audit + phased plan. Read the relevant section before backend
  or frontend work.
- `FEATURES.md` — what's actually built vs. built-but-dead vs. roadmap. Check before assuming a
  documented feature works, and before adding a "new" feature that may already half-exist.
- `PROGRESS.md` — the live tracker. **Update it whenever you complete a task** (check the box,
  add a one-line dated note). Check it first — findings in `IMPLEMENTATION.md` may already be
  fixed.

## The one gotcha you must know

As of the 2026-08-16 audit, `api/routes/guru.py::_prepare()` bypasses
`rag/pipeline.py::GyanadevaRAGPipeline.answer()` entirely — it reimplements retrieval/prompting
inline and skips the scope guard, faithfulness check, and score updates that the pipeline class
implements. **Check `PROGRESS.md` Phase 1 status before assuming this is still true** — it may
already be fixed. If you're touching the chat flow, verify by reading `api/routes/guru.py`
directly rather than trusting this note.

## Environment constraints in this sandbox

There is no `.env` file, no Python virtualenv, no `node_modules`, and no live MongoDB/Qdrant/
Sarvam credentials configured here. That means:
- Backend changes can be verified statically (types, imports, mocked unit tests in
  `tests/test_all.py`) but not by actually running the API against live services.
- Frontend changes can be verified via `npm install && npm run build`/`tsc` and a local dev
  server for pure UI review, but full end-to-end chat flows need a running backend + real
  credentials.
- When a change genuinely needs live verification and you can't do it here, say so explicitly
  rather than claiming it works.

## Conventions

- No comments unless the WHY is genuinely non-obvious (hidden constraint, workaround, subtle
  invariant). Never explain WHAT the code does.
- Don't add abstractions, dependencies, or config beyond what the task actually needs. Three
  similar lines beats a premature helper.
- Don't fix unrelated things while doing a focused task — note them in `IMPLEMENTATION.md`'s
  audit section instead if they're not already there.
- Prefer editing existing files over creating new ones.
- Verse citations use the `[BOOK.chapter.verse]` format established in
  `ingestion/chunker.py` (e.g. `BG.2.47`) — keep any new content-handling code consistent with
  this.

## Where to route work

- Backend/API/RAG/DB/auth work → `.claude/agents/backend-rag.md`
- Frontend/React/UX work → `.claude/agents/frontend.md`
- Data pipeline / corpus / ingestion work → `.claude/agents/content-ingestion.md`
