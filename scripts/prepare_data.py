"""
scripts/prepare_data.py — Download and structure all three books correctly.

Run this ONCE before ingestion:
    python scripts/prepare_data.py --all

What it does:
  1. Downloads the Bhagavad Gita from the `gita/gita` dataset (Shri Purohit
     Swami's modern-English translation, joined against verse.json to
     recover each verse's chapter) -> splits into 18 chapter files:
     [BG.<chapter>.<verse>]
  2. Downloads Ganguli's Mahabharata (Gutenberg #15474-15477, 4 combined
     volumes) -> splits each volume into its real per-parva files by the
     in-text "BOOK n" / "<NAME> PARVA" headers, then labels every paragraph
     with the real in-text "SECTION" number: [MB.<parva>.<section>]
  3. Downloads the Valmiki Ramayana verse-level dataset (Ashutosh-Vijay/
     Valmiki_Ramayan_Dataset, modern-English `explanation` field, all 7
     kandas including Uttara) -> splits into its 7 kandas, labels every
     shloka with its real in-text sarga number: [RY.<kanda>.<sarga>], with
     the actual shloka number carried separately (format_shloka_marker) so
     the citation prose can name the real shloka range within that sarga.

Both the Gita and Ramayana previously used 19th-century verse translations
(Edwin Arnold's "Song Celestial", Ralph Griffith's rhyming, diacritic-heavy
Ramayana) that neither children nor the embedding model could match against
plain-English queries -- see IMPLEMENTATION.md for the rationale. Mahabharata
is untouched: Ganguli's translation was previously (wrongly) assumed to exist
on Gutenberg as 18 separate per-parva ebooks -- it doesn't. The correct IDs
are 4 combined volumes; the previous hardcoded per-parva ID map pointed at
unrelated books (e.g. a 1919 romance collection for "Adi Parva"). See
IMPLEMENTATION.md §2.8.
"""
from __future__ import annotations
import re, sys, time, unicodedata
from pathlib import Path

try:
    import requests
except ImportError:
    sys.exit("pip install requests")

# ingestion.chunker's section-name registries are the single source of truth
# for parva/kanda/chapter numbering and the Ramayana shloka-marker format --
# importing them (rather than re-declaring a second divergent copy here) is
# what the previous hardcoded Gutenberg-ID map should have done; that
# divergence is the root cause of the corruption this rewrite fixes.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ingestion.chunker import PARVA_NAMES, KANDA_NAMES, CHAPTER_NAMES, format_shloka_marker

HEADERS = {"User-Agent": "GyanaDev-Educational/1.0 (Student learning app)"}

DATA  = Path("data/sources")
GITA  = DATA / "bhagavad_gita"
MBH   = DATA / "mahabharata"
RAM   = DATA / "ramayana"

# ── Bhagavad Gita source (gita/gita, Unlicense) ─────────────────────
# `translation.json` rows don't carry their chapter directly -- verseNumber
# is only the verse's position *within* its chapter -- so the real chapter
# must be recovered by joining verse_id against verse.json. Verified during
# this migration: 701 rows for this author, join produces all 18 chapters
# with the documented verse counts (ch.1=47, ch.2=72, ch.18=78), zero misses.
GITA_TRANSLATION_URL = "https://raw.githubusercontent.com/gita/gita/main/data/translation.json"
GITA_VERSE_URL       = "https://raw.githubusercontent.com/gita/gita/main/data/verse.json"
GITA_AUTHOR_NAME     = "Shri Purohit Swami"

# Ganguli's Mahabharata on Gutenberg is 4 combined volumes, not 18 per-parva
# ebooks. Each volume is split below by its real "BOOK n" headers:
#   15474 = Volume 1 -> Books 1-3   (Adi, Sabha, Vana)
#   15475 = Volume 2 -> Books 4-7   (Virata, Udyoga, Bhishma, Drona)
#   15476 = Volume 3 -> Books 8-12  (Karna, Shalya, Sauptika, Stri, Shanti)
#   15477 = Volume 4 -> Books 13-18 (Anushasana ... Svargarohana)
MBH_VOLUME_IDS = [15474, 15475, 15476, 15477]

# ── Ramayana source (Ashutosh-Vijay/Valmiki_Ramayan_Dataset, MIT) ───
# One row per shloka: {kanda, sarga, shloka, shloka_text, transliteration,
# translation, explanation, comments}. `translation` is a word-by-word
# Sanskrit gloss -- `explanation` is the clean English prose we want. Covers
# all 7 kandas, including Uttara Kanda (absent from the old Griffith source).
RAMAYANA_DATA_URL = (
    "https://raw.githubusercontent.com/Ashutosh-Vijay/Valmiki_Ramayan_Dataset"
    "/main/data/Valmiki_Ramayan_Shlokas.json"
)
_KANDA_NAME_TO_NUM = {name: num for num, name in KANDA_NAMES.items()}

# ── Helpers ────────────────────────────────────────────────────────


def fetch_json(url: str, timeout: int = 120):
    """Fetch and parse a JSON dataset, retrying transient failures."""
    for attempt in range(3):
        try:
            r = requests.get(url, headers=HEADERS, timeout=timeout)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            print(f"  retry {attempt+1}: error fetching {url}: {e}")
            time.sleep(2)
    print(f"  ✗ Failed to fetch {url}")
    return None

def fetch(gutenberg_id: int) -> str | None:
    """Try multiple URL patterns for a Gutenberg text, retrying on truncated
    transfers (observed in practice: identical URLs occasionally returned a
    short response body with no error, well short of the server's own
    Content-Length -- always verify length before accepting a download)."""
    urls = [
        f"https://www.gutenberg.org/cache/epub/{gutenberg_id}/pg{gutenberg_id}.txt",
        f"https://www.gutenberg.org/files/{gutenberg_id}/{gutenberg_id}.txt",
        f"https://www.gutenberg.org/files/{gutenberg_id}/{gutenberg_id}-0.txt",
    ]
    for url in urls:
        for attempt in range(3):
            try:
                r = requests.get(url, headers=HEADERS, timeout=120)
                if r.status_code != 200:
                    break
                expected = r.headers.get("Content-Length")
                if expected and int(expected) != len(r.content):
                    print(f"  retry {attempt+1}: truncated ({len(r.content)}/{expected} bytes)")
                    time.sleep(2)
                    continue
                if len(r.text) > 5000:
                    print(f"  ✓ {url.split('/')[-1]} ({len(r.text)//1024} KB)")
                    return r.text
            except Exception as e:
                print(f"  error fetching {url}: {e}")
                time.sleep(2)
    print(f"  ✗ All URLs failed for #{gutenberg_id}")
    return None


def strip_gutenberg(raw: str) -> str:
    """Remove Project Gutenberg header/footer."""
    lines = raw.splitlines()
    start, end = 0, len(lines)
    for i, ln in enumerate(lines):
        if "*** START OF" in ln.upper():
            start = i + 1
            break
    for i, ln in enumerate(lines):
        if "*** END OF" in ln.upper():
            end = i
            break
    text = "\n".join(lines[start:end])
    text = re.sub(r"\r\n", "\n", text)
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    return text.strip()


_ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def roman_to_int(s: str) -> int:
    total, prev = 0, 0
    for ch in reversed(s.upper()):
        v = _ROMAN_VALUES[ch]
        total = total - v if v < prev else total + v
        prev = max(prev, v)
    return total


def _strip_diacritics(s: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if not unicodedata.combining(ch))


def label_paragraphs(body: str, book_code: str, outer_num: int, inner_num: int) -> str:
    """Label every real paragraph in a section/canto body as [BOOK.x.y],
    collapsing soft-wrapped lines into one line per paragraph so the label
    and its text satisfy chunker.py's line-anchored VERSE_LABEL_RE. Short
    fragments (<15 chars) are dropped -- these are almost always footnote
    anchor artifacts (e.g. a lone ".(7)" from a wrapped superscript), not
    content."""
    paras = [p.strip() for p in re.split(r"\n{2,}", body) if p.strip()]
    lines = []
    for p in paras:
        collapsed = " ".join(p.split())
        if len(collapsed) < 15:
            continue
        lines.append(f"[{book_code}.{outer_num}.{inner_num}] {collapsed}")
    return "\n\n".join(lines)


# ── Bhagavad Gita ────────────────────────────────────────────────

def clean_gita_description(text: str) -> str:
    """A handful of rows carry a leading editorial "Revised:\\n" marker
    (observed: BG.2.48) left over from the dataset's own compilation --
    strip it and collapse the embedded newline along with it. A few dozen
    rows also carry an occasional diacritic on a proper noun (e.g.
    "Vivaswān", "Prāṇa") -- fold those to plain ASCII too, consistent with
    the whole point of this migration (a child typing "prana" should match)."""
    text = re.sub(r"^\s*revised:\s*", "", text, flags=re.IGNORECASE)
    return " ".join(_strip_diacritics(text).split())


def process_gita():
    print("\n📖 BHAGAVAD GITA (Shri Purohit Swami translation, gita/gita dataset)")
    GITA.mkdir(parents=True, exist_ok=True)

    translation = fetch_json(GITA_TRANSLATION_URL)
    verses      = fetch_json(GITA_VERSE_URL)
    if not translation or not verses:
        print("  Cannot download Gita source data. Check your internet connection.")
        return 0

    verse_by_id = {v["id"]: v for v in verses}
    rows = [r for r in translation
            if r.get("lang") == "english" and r.get("authorName") == GITA_AUTHOR_NAME]
    if len(rows) != 701:
        print(f"  ⚠ Expected 701 rows for {GITA_AUTHOR_NAME!r}, got {len(rows)} "
              f"-- source dataset may have changed, verify before trusting the output")

    by_chapter: dict[int, list[tuple[int, str]]] = {}
    unjoined = 0
    for r in rows:
        v = verse_by_id.get(r["verse_id"])
        if not v:
            unjoined += 1
            continue
        by_chapter.setdefault(v["chapter_number"], []).append(
            (v["verse_number"], clean_gita_description(r["description"]))
        )
    if unjoined:
        print(f"  ⚠ {unjoined} rows could not be joined to a verse -- skipped")

    saved = 0
    for ch_num in sorted(by_chapter):
        ch_name       = CHAPTER_NAMES.get(ch_num, f"Chapter {ch_num}")
        verses_sorted = sorted(by_chapter[ch_num])
        lines         = [f"[BG.{ch_num}.{v}] {t}" for v, t in verses_sorted]
        header = f"BHAGAVAD GITA — Chapter {ch_num}: {ch_name}\n{GITA_AUTHOR_NAME} translation\n\n"
        fname  = f"chapter_{ch_num:02d}_{ch_name.lower().replace(' ', '_').replace('/', '_')[:30]}.txt"
        (GITA / fname).write_text(header + "\n".join(lines), encoding="utf-8")
        print(f"  ✓ Chapter {ch_num}: {ch_name} ({len(verses_sorted)} verses)")
        saved += 1

    missing = sorted(set(range(1, 19)) - set(by_chapter))
    if missing:
        print(f"  ⚠ Missing chapters after join: {missing}")
    return saved


# ── Mahabharata ────────────────────────────────────────────────────

_MBH_BOOK_RE = re.compile(r"^BOOK (\d+)\s*$", re.MULTILINE)
_MBH_SECTION_ROMAN_RE = re.compile(r"^SECTION ([IVXLCM]+)(?:-[IVXLCM]+)?\s*$", re.MULTILINE)
_MBH_SECTION_BARE_RE  = re.compile(r"^(\d{1,4})\s*$", re.MULTILINE)


def split_mbh_books(text: str) -> dict[int, str]:
    """Split one volume's stripped text into {parva_number: parva_text} by
    real in-text 'BOOK n' headers -- never assume one download = one parva."""
    matches = list(_MBH_BOOK_RE.finditer(text))
    books: dict[int, str] = {}
    for i, m in enumerate(matches):
        book_num = int(m.group(1))
        seg_end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        books[book_num] = text[m.end():seg_end]
    return books


def split_mbh_sections(book_text: str) -> list[tuple[int, str]]:
    """Split a parva's text into (section_number, section_text) pairs.
    Most parvas use 'SECTION <roman>' headers; a few (observed: Karna,
    Shalya, Sauptika, Stri, Mausala, Mahaprasthanika, Svargarohana) instead
    use a bare integer alone on its own line. Only accept the bare-integer
    reading if it is a clean 1..N monotonic sequence, to avoid matching
    stray numbers (footnote markers, dates) as section headers."""
    matches: list[re.Match] = list(_MBH_SECTION_ROMAN_RE.finditer(book_text))
    if matches:
        get_num = lambda m: roman_to_int(m.group(1))
    else:
        bare = list(_MBH_SECTION_BARE_RE.finditer(book_text))
        nums = [int(m.group(1)) for m in bare]
        if nums and nums[0] == 1 and all(b - a == 1 for a, b in zip(nums, nums[1:])):
            matches, get_num = bare, (lambda m: int(m.group(1)))
        else:
            return []

    sections = []
    for i, m in enumerate(matches):
        seg_end = matches[i + 1].start() if i + 1 < len(matches) else len(book_text)
        sections.append((get_num(m), book_text[m.end():seg_end]))
    return sections


def process_mahabharata():
    print("\n📖 MAHABHARATA (Ganguli translation, 1883-1896)")
    MBH.mkdir(parents=True, exist_ok=True)

    saved = 0
    seen_parvas: set[int] = set()
    for gid in MBH_VOLUME_IDS:
        print(f"  Downloading volume #{gid}...", end=" ", flush=True)
        raw = fetch(gid)
        if not raw:
            continue

        text = strip_gutenberg(raw)
        books = split_mbh_books(text)
        if not books:
            print(f"  ✗ No 'BOOK n' headers found in volume #{gid} — skipping")
            continue

        for book_num, book_text in sorted(books.items()):
            if book_num not in PARVA_NAMES:
                print(f"  ✗ Unexpected book number {book_num} in volume #{gid} — skipping")
                continue
            parva_name = PARVA_NAMES[book_num]

            sections = split_mbh_sections(book_text)
            if not sections:
                print(f"  ✗ No section markers found for parva {book_num} ({parva_name}) — skipping")
                continue

            labeled_blocks = [
                block for sec_num, sec_text in sections
                if (block := label_paragraphs(sec_text, "MB", book_num, sec_num))
            ]
            body   = "\n\n".join(labeled_blocks)
            header = f"MAHABHARATA — {parva_name} (Parva {book_num})\nKisari Mohan Ganguli translation\n\n"
            fname  = f"{book_num:02d}_{parva_name.lower().replace(' ', '_')}.txt"
            (MBH / fname).write_text(header + body, encoding="utf-8")
            print(f"  ✓ Parva {book_num} ({parva_name}): {len(body)//1024} KB, {len(sections)} sections")
            seen_parvas.add(book_num)
            saved += 1
        time.sleep(1)  # polite delay

    missing = sorted(set(PARVA_NAMES) - seen_parvas)
    if missing:
        print(f"  ⚠ Missing parvas after download: {[PARVA_NAMES[n] for n in missing]}")
    return saved


# ── Ramayana ───────────────────────────────────────────────────────

# The dataset's `explanation` field is overwhelmingly clean English prose,
# but a systematic audit while building this migration found three real
# defects, all fixed here:
#
# 1. ~530 of 23,291 rows (almost exactly one per sarga -- its closing,
#    colophon shloka) embed an untranslated Sanskrit colophon in the
#    *middle* of the English text, e.g. "...poured. इत्यार्षे
#    श्रीमद्रामायणे वाल्मीकीय आदिकाव्ये ... सर्ग:।। Thus ends the
#    twentieth sarga..." (a few dozen instead say "This is the end of the
#    Nth sarga..."). One row (Bala Kanda 20.27) has a garbled mid-sentence
#    transliteration glitch in the same spot instead of clean Devanagari.
# 2. A handful of rows use a lone Devanagari/Bengali danda (।/॥/৷, a
#    sentence-end mark, not a letter) *mid-sentence* with no colophon
#    following at all (e.g. Ayodhya Kanda 15.32-40) -- naively cutting at
#    the first non-ASCII byte there silently dropped the back half of a
#    real, unrelated sentence. Danda marks carry no content on their own,
#    so they're normalized away before colophon detection runs, and only a
#    genuine Devanagari *letter* triggers the colophon cut.
# 3. ~137 rows have a stray leading byte-order-mark; ~230 more use common
#    English typographic punctuation (em/en dash, curly quotes) or an
#    occasional diacritic on a transliterated term (e.g. "Vivaswān") that
#    a naive "first non-ASCII byte" cut would also have wrongly treated as
#    the start of colophon junk.
#
# Verified over the full 23,291 rows: 0 retain any non-ASCII character
# after cleanup, 0 become empty, and the earlier bug (a first cut that used
# *any* non-ASCII byte as the trigger) was measured losing >40% of the row
# on 357 rows before this fix -- now 5 (all a rare "Sanskrit term with
# inline English gloss" footnote style, e.g. Sundara Kanda 11.14, where the
# genuinely mid-sentence Devanagari isn't a colophon and the trailing gloss
# text after it is lost; accepted as a known minor residual since it's
# philological trivia, not narrative content, and vanishingly rare).
_PUNCT_MAP = {
    "—": "-", "–": "-", "‘": "'", "’": "'",
    "“": '"', "”": '"', "\xa0": " ", "﻿": "",
}
_DANDA_RE             = re.compile(r"[।॥৷]+")
_DEVANAGARI_LETTER_RE = re.compile(r"[ऀ-ॿ]")
_COLOPHON_TAIL_RE     = re.compile(r"(?:Thus ends|This is the end of).*", re.IGNORECASE | re.DOTALL)


def clean_ramayana_explanation(text: str) -> str:
    for src, dst in _PUNCT_MAP.items():
        text = text.replace(src, dst)
    text = _DANDA_RE.sub(" ", text)
    text = _strip_diacritics(text)

    m0 = _DEVANAGARI_LETTER_RE.search(text)
    if m0 is None:
        cleaned = text
    else:
        before, after = text[:m0.start()], text[m0.start():]
        m = _COLOPHON_TAIL_RE.search(after)
        cleaned = (before.rstrip() + " " + (m.group(0) if m else "")).strip()

    cleaned = "".join(c for c in cleaned if ord(c) < 128)
    cleaned = re.sub(r"[\s(\[]+$", "", " ".join(cleaned.split()))
    return cleaned.strip()


# 5 of 23,291 rows have a placeholder instead of real content ("Missing" x3
# in Aranya Kanda, "In Progress" x2 in Kishkindha Kanda) -- drop them rather
# than embed a placeholder as if it were scripture.
_PLACEHOLDER_EXPLANATION_RE = re.compile(
    r"^\s*(missing|in progress|tbd|n/a|todo|pending|not available|incomplete)\s*\.?\s*$",
    re.IGNORECASE,
)


def process_ramayana():
    print("\n📖 RAMAYANA (Valmiki, modern-English explanation field, "
          "Ashutosh-Vijay/Valmiki_Ramayan_Dataset)")
    RAM.mkdir(parents=True, exist_ok=True)

    print("  Downloading Ramayana dataset (~29MB)...", end=" ", flush=True)
    rows = fetch_json(RAMAYANA_DATA_URL)
    if not rows:
        print("  Cannot download Ramayana source data. Check your internet connection.")
        return 0
    print(f"{len(rows):,} shlokas")

    # {kanda_num: {sarga_num: [(shloka_num, text), ...]}}
    by_kanda: dict[int, dict[int, list[tuple[int, str]]]] = {}
    skipped_placeholder = 0
    skipped_unknown_kanda: set[str] = set()
    for r in rows:
        kanda_num = _KANDA_NAME_TO_NUM.get(r["kanda"])
        if kanda_num is None:
            skipped_unknown_kanda.add(r["kanda"])
            continue
        cleaned = clean_ramayana_explanation(r["explanation"])
        if not cleaned or _PLACEHOLDER_EXPLANATION_RE.match(cleaned):
            skipped_placeholder += 1
            continue
        by_kanda.setdefault(kanda_num, {}).setdefault(r["sarga"], []).append(
            (r["shloka"], cleaned)
        )

    if skipped_unknown_kanda:
        print(f"  ✗ Unrecognized kanda name(s) {sorted(skipped_unknown_kanda)} — rows skipped")
    if skipped_placeholder:
        print(f"  ⚠ Skipped {skipped_placeholder} shlokas with missing/placeholder explanations")

    saved = 0
    for kanda_num in sorted(by_kanda):
        kanda_name = KANDA_NAMES[kanda_num]
        sargas = by_kanda[kanda_num]

        lines = []
        for sarga_num in sorted(sargas):
            for shloka_num, text in sorted(sargas[sarga_num]):
                marker = format_shloka_marker(shloka_num)
                lines.append(f"[RY.{kanda_num}.{sarga_num}] {marker}{text}")

        body   = "\n".join(lines)
        header = (f"RAMAYANA — {kanda_name} (Kanda {kanda_num})\n"
                  f"Valmiki, modern-English explanation "
                  f"(Ashutosh-Vijay/Valmiki_Ramayan_Dataset)\n\n")
        fname  = f"{kanda_num:02d}_{kanda_name.lower().replace(' ', '_')}.txt"
        (RAM / fname).write_text(header + body, encoding="utf-8")
        n_shlokas = sum(len(v) for v in sargas.values())
        print(f"  ✓ Kanda {kanda_num} ({kanda_name}): {len(sargas)} sargas, {n_shlokas} shlokas")
        saved += 1

    missing = sorted(set(KANDA_NAMES) - set(by_kanda))
    if missing:
        print(f"  ⚠ Missing kandas after processing: {[KANDA_NAMES[n] for n in missing]}")
    return saved


# ── Stats ──────────────────────────────────────────────────────────

def show_stats():
    print("\n📊 Data folder contents:")
    total = 0
    for d in [GITA, MBH, RAM]:
        files = sorted(d.glob("*.txt")) if d.exists() else []
        sz    = sum(f.stat().st_size for f in files)
        total += sz
        print(f"  {d.name}/  {len(files)} files  {sz//1024} KB")
        for f in files[:20]:
            lines = f.read_text(errors="replace").count("\n")
            print(f"    {f.name}: {f.stat().st_size//1024} KB, {lines:,} lines")
        if len(files) > 20:
            print(f"    ... and {len(files)-20} more")
    print(f"\n  Total: {total//1024} KB")


# ── Main ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--all",          action="store_true")
    p.add_argument("--gita",         action="store_true")
    p.add_argument("--mahabharata",  action="store_true")
    p.add_argument("--ramayana",     action="store_true")
    p.add_argument("--stats",        action="store_true")
    args = p.parse_args()

    if args.stats:
        show_stats(); sys.exit(0)
    if not any(vars(args).values()):
        p.print_help(); sys.exit(0)

    print("╔══════════════════════════════════════════════════╗")
    print("║  GyanaDev — Book Downloader & Processor         ║")
    print("╚══════════════════════════════════════════════════╝")

    results = {}
    if args.all or args.gita:
        results["Bhagavad Gita"]  = process_gita()
    if args.all or args.mahabharata:
        results["Mahabharata"]    = process_mahabharata()
    if args.all or args.ramayana:
        results["Ramayana"]       = process_ramayana()

    print("\n═══════════════════════════════════════════════════")
    for name, n in results.items():
        print(f"  {'✅' if n else '❌'} {name}: {n} files saved")
    show_stats()
    print("\n  Next: python -m ingestion.ingest --all")
