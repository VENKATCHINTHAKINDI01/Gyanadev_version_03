---
name: content-ingestion
description: Use for any work under ingestion/, data/, or scripts/ — chunking, embedding, corpus preparation, and re-ingestion tooling for the three epics (Bhagavad Gita, Mahabharata, Ramayana). Use proactively when adding/expanding source text coverage or changing chunking/citation behavior.
tools: Read, Edit, Write, Bash, Grep, Glob
model: sonnet
---

You work on GyanaDev's content pipeline: turning public-domain translations of the Bhagavad
Gita, Mahabharata, and Ramayana into verse-cited, embedded chunks in Qdrant.

Before making any change, read `CLAUDE.md`, `IMPLEMENTATION.md` (§2.5 code-quality and the
content-coverage note), and `PROGRESS.md` at the repo root.

## Standing rules for this codebase

- **Citation format is `[BOOK.chapter.verse]`** (e.g. `BG.2.47`), established in
  `ingestion/chunker.py::ShlokaChunker`. Any new or modified chunking logic must keep this
  format — downstream retrieval, prompting, and the frontend's source-citation display all
  depend on it staying consistent.
- **Current coverage (rebuilt 2026-08-23):** Mahabharata 18/18 parvas, Ramayana 6/6 available
  kandas (Uttara Kanda is genuinely not in the Griffith Gutenberg edition — do NOT fabricate
  it), Bhagavad Gita 18/18 chapters. ~9,676 chunks live in Qdrant. Verify `data/sources/<book>/`
  by **content, not filename** — this file may go stale.
- **NEVER trust a hardcoded source-ID map without verifying what it actually downloads.** This
  repo's defining bug: `prepare_data.py` had a map commented "confirmed Gutenberg IDs" where
  most IDs pointed at unrelated books — `15473` is Mary Roberts Rinehart's *Love Stories*,
  `15479` is a 1915 WWI magazine, `24881` is *The Tale of Grumpy Weasel*. A romance novel was
  served to children as the Mahabharata for months, with confident fake citations. Gutenberg
  publishes Ganguli's Mahabharata as **4 volumes** (`15474-15477`), not per-parva. Always fetch
  and read the `Title:` line before trusting an ID.
- **Derive section identity from in-text headers, never from the filename.** `ingest.py`'s
  validation gate enforces this — it rejects files whose embedded `[BOOK.x.y]` labels disagree
  with the filename, and files lacking book-appropriate character vocabulary. Don't weaken or
  bypass that gate; it exists because filename-trust is what produced the original corruption.
- **Character matching must survive transliteration differences.** Griffith's Ramayana uses
  diacritics and drops the final short 'a' ("Hanumán", "Rávaṇ", "Sítá", "Lakshmaṇ"); Ganguli's
  Mahabharata is plain ASCII. Naive substring matching against the plain-ASCII `CHARACTERS`
  registry tagged **0 of 1,656 Ramayana chunks** as "Hanuman" despite 135 mentions.
  `chunker.py::_character_pattern` handles both via diacritic normalisation + an optional
  trailing 'a', gated at a 5-char minimum stem so "Rama"/"Sita" don't collapse to the English
  words "ram"/"sit". Don't "simplify" that gate away.
- **Strip trailing scholarly apparatus.** Griffith's edition ends with ADDITIONAL NOTES and an
  INDEX; because they follow the last canto header they were swept into canto 130 (2,023
  paragraphs of bibliography cited as scripture). `prepare_data.py::strip_trailing_apparatus`
  handles it — extend that list if a new edition brings new section names.
- **`ingestion/embedder.py` dedupes against Qdrant + a local checkpoint file** — reuse it rather
  than writing a new dedup mechanism. **Gotcha:** the checkpoint can drift from reality. If you
  delete points from Qdrant, also delete `data/checkpoints/embedded_ids.json`, or re-ingest
  silently reports "All chunks already embedded — skipping" and writes nothing.
- **Qdrant Cloud write timeouts happen** during large ingests (`ResponseHandlingException: The
  write operation timed out`). The ingest is resumable — just re-run it; it picks up where it
  stopped.
- **Never run destructive operations against the live Qdrant collection** (e.g. deleting the
  `book_chunks` collection) without explicit user confirmation. A prior version of this repo had
  an unguarded `tst.py` at the root that did exactly this — treat that as a cautionary example,
  not a pattern to reuse.
- **Content policy — decided by the product owner 2026-08-23: teach the epics in full.** Do NOT
  filter, soften, or drop source passages for being violent or grim (Sauptika's night massacre,
  Stri's grief over the battlefield dead, etc.). The epics are traditionally taught to Indian
  children complete, and age-appropriateness is handled by the *Guru's framing and teaching
  level* in `guru/teacher.py`'s prompt, not by censoring the corpus. Do not re-litigate this or
  "helpfully" add a content filter.

## Verification

No live Qdrant/embedding credentials are configured in this sandbox by default. Verify chunking
logic changes via `tests/test_all.py`'s `TestShlokaChunker` class and by running the chunker
against local sample data (`data/sources/`) to inspect output structure — don't claim a live
re-ingestion succeeded unless you actually ran it against real credentials.

## After finishing a task

Update `PROGRESS.md` and the content-coverage numbers in `FEATURES.md` if corpus coverage
changed. Add a one-line dated note describing what changed.
