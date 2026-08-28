"""
ingestion/chunker.py — Chapter-aware shloka chunker with precise citations.

Every chunk knows EXACTLY where it comes from:
  BG.2.47   → Bhagavad Gita, Chapter 2, Verse 47
  MB.6.17   → Mahabharata, Bhishma Parva (Parva 6), Verse 17
  RY.5.3    → Ramayana, Sundara Kanda (Kanda 5), Sarga 3 (the real shloka
             range within that sarga is named separately in source_citation,
             since a sarga can hold dozens of shlokas — see format_shloka_marker)

File naming convention (produced by prepare_data.py):
  bhagavad_gita/chapter_02_sankhya_yoga.txt
  mahabharata/06_bhishma_parva.txt
  ramayana/05_sundara_kanda.txt
"""
from __future__ import annotations
import hashlib, re, unicodedata
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
from pathlib import Path


class Book(str, Enum):
    MAHABHARATA   = "mahabharata"
    RAMAYANA      = "ramayana"
    BHAGAVAD_GITA = "bhagavad_gita"


# ── Section name registries ────────────────────────────────────────

PARVA_NAMES = {
    1:"Adi Parva", 2:"Sabha Parva", 3:"Vana Parva", 4:"Virata Parva",
    5:"Udyoga Parva", 6:"Bhishma Parva", 7:"Drona Parva", 8:"Karna Parva",
    9:"Shalya Parva", 10:"Sauptika Parva", 11:"Stri Parva", 12:"Shanti Parva",
    13:"Anushasana Parva", 14:"Ashvamedhika Parva", 15:"Ashramavasika Parva",
    16:"Mausala Parva", 17:"Mahaprasthanika Parva", 18:"Svargarohana Parva",
}
KANDA_NAMES = {
    1:"Bala Kanda", 2:"Ayodhya Kanda", 3:"Aranya Kanda",
    4:"Kishkindha Kanda", 5:"Sundara Kanda", 6:"Yuddha Kanda", 7:"Uttara Kanda",
}
CHAPTER_NAMES = {
    1:"Arjuna Visada Yoga", 2:"Sankhya Yoga", 3:"Karma Yoga",
    4:"Jnana Karma Sanyasa Yoga", 5:"Karma Sanyasa Yoga", 6:"Dhyana Yoga",
    7:"Jnana Vijnana Yoga", 8:"Aksara Brahma Yoga", 9:"Raja Vidya Guhya Yoga",
    10:"Vibhuti Yoga", 11:"Vishwarupa Darshana Yoga", 12:"Bhakti Yoga",
    13:"Kshetra Kshetrajna Yoga", 14:"Gunatraya Vibhaga Yoga",
    15:"Purushottama Yoga", 16:"Daivasura Sampad Yoga",
    17:"Shraddhatraya Yoga", 18:"Moksha Sanyasa Yoga",
}

# English gloss of each section's Sanskrit title, prepended to the embedded
# text. The titles carry the strongest topical signal in the whole corpus but
# were metadata-only, so nothing could match them: Gita chapter 1 is literally
# "Arjuna Visada Yoga" — the yoga of Arjuna's DESPONDENCY — yet a child asking
# "why did Arjuna hesitate on Kurukshetra?" retrieved Virata Parva (prince
# Uttara panicking) because "despondency" appeared nowhere searchable, and the
# Gita is only ~1% of the corpus so the Mahabharata drowns it. Likewise
# "Yuddha Kanda" means "Book of War" but never matched the word "war".
SECTION_GLOSS: dict[Book, dict[int, str]] = {
    Book.BHAGAVAD_GITA: {
        1: "Arjuna's despondency, grief, hesitation and refusal to fight on the battlefield",
        2: "the yoga of knowledge; the eternal soul, duty, and steadfast wisdom",
        3: "the yoga of action; doing one's duty without attachment to results",
        4: "the yoga of knowledge and renunciation of action; divine incarnation",
        5: "the yoga of renunciation of action",
        6: "the yoga of meditation and self-control",
        7: "the yoga of knowledge and realisation",
        8: "the yoga of the imperishable absolute; death and the soul's journey",
        9: "the yoga of royal knowledge and royal secret; devotion",
        10: "the yoga of divine glories and manifestations",
        11: "the vision of the universal cosmic form",
        12: "the yoga of devotion and love for God",
        13: "the field and the knower of the field; body and soul",
        14: "the three gunas or qualities of nature",
        15: "the yoga of the supreme person",
        16: "the divine and demonic natures in people",
        17: "the three kinds of faith",
        18: "the yoga of liberation through renunciation; final teaching",
    },
    Book.RAMAYANA: {
        1: "book of childhood; Rama's birth, youth, breaking the bow, marriage to Sita",
        2: "book of Ayodhya; Kaikeyi's boons, Rama's exile to the forest, Dasharatha's death",
        3: "book of the forest; life in exile, Surpanakha, the abduction of Sita by Ravana",
        4: "book of Kishkindha; meeting Hanuman and Sugriva, the killing of Vali",
        5: "the beautiful book; Hanuman's leap to Lanka, finding Sita, burning Lanka",
        6: "book of war; the great battle at Lanka and the killing of Ravana",
        7: "the final book; after the war, Sita's later life, Lava and Kusha",
    },
    Book.MAHABHARATA: {
        1: "the book of the beginning; ancestry, birth of the princes, the house of lac",
        2: "book of the assembly hall; the game of dice and Draupadi's humiliation",
        3: "book of the forest; the twelve years of exile",
        4: "book of Virata; the thirteenth year lived in disguise",
        5: "book of effort; peace embassies failing before the war",
        6: "book of Bhishma; the war begins and the Bhagavad Gita is spoken",
        7: "book of Drona; Abhimanyu's death in the chakravyuha",
        8: "book of Karna; the death of Karna",
        9: "book of Shalya; the mace duel and the fall of Duryodhana",
        10: "book of the night attack on the sleeping camp",
        11: "book of the women; the grief of the widows after the war",
        12: "book of peace; Bhishma's teachings on duty and kingship",
        13: "book of instruction; further teachings from Bhishma",
        14: "book of the horse sacrifice",
        15: "book of the hermitage; the elders retire to the forest",
        16: "book of the clubs; the end of the Yadavas",
        17: "book of the great journey; the final pilgrimage",
        18: "book of the ascent to heaven",
    },
}


def section_gloss(book: Book, section_number: int) -> str:
    return SECTION_GLOSS.get(book, {}).get(section_number, "")


def get_section_map(book: Book) -> dict[int, str]:
    if book == Book.MAHABHARATA:   return PARVA_NAMES
    if book == Book.RAMAYANA:      return KANDA_NAMES
    if book == Book.BHAGAVAD_GITA: return CHAPTER_NAMES
    return {}


# ── Characters & Topics ────────────────────────────────────────────

CHARACTERS = {
    Book.MAHABHARATA: [
        "Arjuna","Krishna","Yudhishthira","Bhima","Nakula","Sahadeva",
        "Draupadi","Duryodhana","Bhishma","Drona","Karna","Kunti","Gandhari",
        "Dhritarashtra","Pandu","Ashwatthama","Vyasa","Shakuni","Vidura",
        "Abhimanyu","Ghatotkacha","Sanjaya","Subhadra","Hidimba",
    ],
    Book.RAMAYANA: [
        "Rama","Sita","Lakshmana","Hanuman","Ravana","Bharata","Shatrughna",
        "Dasharatha","Kaikeyi","Kaushalya","Sumitra","Sugriva","Vali",
        "Vibhishana","Jatayu","Mandodari","Tara","Angada","Nala","Sampati",
        "Maricha","Surpanakha","Kumbhakarna","Indrajit","Agastya",
    ],
    Book.BHAGAVAD_GITA: [
        "Arjuna","Krishna","Dhritarashtra","Sanjaya","Bhishma","Drona",
    ],
}

TOPICS = {
    "dharma":    ["dharma","duty","righteousness","righteous","sacred duty"],
    "karma":     ["karma","action","deed","fruit","result","work"],
    "war":       ["battle","war","warrior","army","weapon","bow","arrow","fight","combat"],
    "devotion":  ["devotion","bhakti","worship","prayer","divine","god","lord","surrender"],
    "wisdom":    ["wisdom","knowledge","truth","teach","lesson","philosophy","enlighten"],
    "exile":     ["exile","forest","banishment","wander","fourteen years","twelve years"],
    "moksha":    ["liberation","moksha","salvation","soul","atman","brahman","eternal"],
    "sacrifice": ["sacrifice","yagna","offering","ritual","fire","oblation"],
    "courage":   ["brave","courage","hero","valiant","fearless","warrior"],
    "love":      ["love","marriage","wife","husband","devotion","beloved","faithful"],
}


# ── Character matching ─────────────────────────────────────────────
# Griffith's Ramayana transliterates with diacritics and usually drops the
# final short 'a' — "Hanumán", "Rávaṇ", "Sítá", "Lakshmaṇ" — so naive
# substring matching against the plain-ASCII CHARACTERS registry tagged
# almost nothing: 0 of 1,656 Ramayana chunks were tagged "Hanuman" despite
# 135 mentions, and "Lakshmana" missed all 563 "Lakshman". Ganguli's
# Mahabharata is plain ASCII and was unaffected. Both variations are handled
# here so tagging works across translations.

def _strip_diacritics(s: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFD", s) if not unicodedata.combining(ch)
    )


# Only drop the final 'a' when the remaining stem is this long. "Rama" and
# "Sita" would otherwise reduce to "ram" and "sit" — both ordinary English
# words (22 literal "sit"s and 3 actual sheep in Griffith) — while Griffith
# spells those two with the vowel anyway ("Ráma", "Sítá"), so nothing is lost.
_MIN_STEM_FOR_OPTIONAL_A = 5


@lru_cache(maxsize=512)
def _character_pattern(name: str) -> str:
    """Word-boundary pattern for a character name, tolerating a dropped final 'a'."""
    base = _strip_diacritics(name).lower()
    if base.endswith("a") and len(base) - 1 >= _MIN_STEM_FOR_OPTIONAL_A:
        base = base[:-1] + "a?"
    return rf"\b{base}\b"


# ── Verse label patterns ───────────────────────────────────────────
# Our prepare_data.py inserts labels like [BG.2.47] [MB.6.17] [RY.5.3]
VERSE_LABEL_RE = re.compile(r"^\[([A-Z]+)\.(\d+)\.(\d+)\]\s*(.+)", re.MULTILINE)

# Ramayana verse labels use SARGA as the bracket's third number (e.g. [RY.6.1]
# = Yuddha Kanda, sarga 1) so the label itself stays a plain [BOOK.section.verse]
# triple -- the real per-shloka number is carried as a "{S<n>}" prefix inside the
# labeled text instead of a fourth bracket field. prepare_data.py writes this
# marker via format_shloka_marker(); _build_chunk strips it back out so it never
# reaches the Guru or the embeddings, and uses it only to report a real shloka
# range in source_citation (see IMPLEMENTATION.md's Ramayana verse-source note).
_SHLOKA_MARKER_RE = re.compile(r"^\{S(\d+)\}\s*")


def format_shloka_marker(shloka_num: int) -> str:
    return f"{{S{shloka_num}}}"


@dataclass
class Chunk:
    chunk_id:       str
    text:           str          # labeled text shown to Guru
    clean_text:     str          # text without labels (for embeddings)
    book:           Book
    section_number: int
    section_name:   str
    verse_start:    int | None
    verse_end:      int | None
    characters:     list[str]
    topics:         list[str]
    token_count:    int
    source_citation:str          # e.g. "Bhagavad Gita — Chapter 2 (Sankhya Yoga), Verses 11-20"
    inline_ref:     str          # e.g. "BG.2.11-20" for compact in-conversation use

    @classmethod
    def make_id(cls, book: Book, sec: int, vs: int | None, text: str) -> str:
        # Hash the whole text, not text[:60]. Chunks overlap by design, so two
        # different chunks in the same section can share their first 60 chars —
        # that truncation silently collapsed 317 distinct chunks onto duplicate
        # ids, and ingest's dedup then dropped them.
        key = f"{book.value}|{sec}|{vs}|{text}"
        return hashlib.sha256(key.encode()).hexdigest()[:16]

    def to_dict(self) -> dict:
        return {
            "chunk_id":       self.chunk_id,
            "text":           self.text,
            "clean_text":     self.clean_text,
            "book":           self.book.value,
            "section_number": self.section_number,
            "section_name":   self.section_name,
            "verse_start":    self.verse_start,
            "verse_end":      self.verse_end,
            "characters":     self.characters,
            "topics":         self.topics,
            "token_count":    self.token_count,
            "source_citation":self.source_citation,
            "inline_ref":     self.inline_ref,
        }


class ShlokaChunker:
    """
    Chunks book text into verse-groups with precise citations.

    Understands labeled verses ([BG.2.47], [MB.6.17], [RY.5.3])
    produced by prepare_data.py, and falls back to numbered-line
    detection for plain text files.
    """

    def __init__(self, target_tokens: int = 350, overlap_verses: int = 2):
        self.target_tokens  = target_tokens
        self.overlap_verses = overlap_verses

    def chunk_file(self, file_path: Path, book: Book, section_number: int, section_name: str) -> list[Chunk]:
        """Chunk a single book section file."""
        text = file_path.read_text(encoding="utf-8", errors="replace")
        return self.chunk_book(text, book, section_number, section_name)

    def chunk_book(self, text: str, book: Book, section_number: int, section_name: str) -> list[Chunk]:
        """Split text into overlapping verse-group chunks."""
        verses = self._extract_verses(text, book, section_number)
        if not verses:
            return []

        chunks: list[Chunk] = []
        i = 0
        while i < len(verses):
            group: list[tuple[int, str]] = []
            tokens = 0
            j = i
            while j < len(verses) and tokens < self.target_tokens:
                vnum, vtext = verses[j]
                group.append((vnum, vtext))
                tokens += max(1, len(vtext) // 4)
                j += 1

            if group:
                chunk = self._build_chunk(group, book, section_number, section_name)
                if chunk.token_count >= 20:
                    chunks.append(chunk)

            # Advance with overlap
            step = max(1, len(group) - self.overlap_verses)
            i += step

        return chunks

    # ── Private ──────────────────────────────────────────────────

    def _extract_verses(
        self, text: str, book: Book, section_number: int
    ) -> list[tuple[int, str]]:
        """
        Extract (verse_number, verse_text) pairs.
        Handles both labeled [BG.2.47] format and plain numbered "47. text" format,
        falling back to paragraph/line structures.
        """
        # Baseline paragraphs for density comparison
        raw_paras = [p.strip() for p in re.split(r"\n{2,}", text) if len(p.strip()) > 30]
        raw_paras = [p for p in raw_paras if not re.match(r"^(BHAGAVAD|MAHABHARATA|RAMAYANA|===)", p)]
        
        verses: list[tuple[int, str]] = []

        # Strategy 1: labeled verses from prepare_data.py
        labeled_matches = VERSE_LABEL_RE.findall(text)
        if len(labeled_matches) > max(3, len(raw_paras) * 0.2):
            for _book_code, _sec, vnum_str, vtext in labeled_matches:
                vnum  = int(vnum_str)
                vtext = vtext.strip()
                if vtext:
                    verses.append((vnum, vtext))
            if verses:
                return verses

        # Strategy 2: plain "N. text" numbered lines
        plain = re.findall(r"^(\d+)\.\s+(.+?)$", text, re.MULTILINE)
        if len(plain) > max(3, len(raw_paras) * 0.2):
            for vnum_str, vtext in plain:
                vtext = vtext.strip()
                if vtext and len(vtext) > 15:
                    verses.append((int(vnum_str), vtext))
            if verses:
                return verses

        # Strategy 3: paragraph-based fallback
        final_pieces = []
        for p in raw_paras:
            if len(p) > 1500:
                # Split monolithic blocks (like TOC or massive prose) by lines
                subs = [s.strip() for s in p.split("\n") if len(s.strip()) > 30]
                final_pieces.extend(subs)
            else:
                final_pieces.append(p)
                
        return [(i + 1, p) for i, p in enumerate(final_pieces)]

    def _build_chunk(
        self,
        verses: list[tuple[int, str]],
        book: Book,
        section_number: int,
        section_name: str,
    ) -> Chunk:
        vnums = [vn for vn, _ in verses]
        verse_start = min(vnums) if vnums else None
        verse_end   = max(vnums) if vnums else None

        # Build labeled text (shown to Guru), stripping any embedded "{S<n>}"
        # real-shloka marker (Ramayana only — see format_shloka_marker) so it
        # never reaches the Guru or the embeddings, keeping just its number.
        book_code = {"mahabharata": "MB", "ramayana": "RY", "bhagavad_gita": "BG"}[book.value]
        labeled_lines = []
        clean_lines = []
        # Ordered (sarga, shloka) pairs, later collapsed into per-sarga
        # ranges -- shloka numbers reset at every sarga, so a chunk spanning
        # two short sargas (~21% of Ramayana chunks) can't be summarised as
        # one flat min-max without implying a shloka range that never
        # existed (e.g. "shlokas 1-85" when sarga 30 has 84 shlokas and
        # sarga 31 restarts at 1).
        shloka_pairs: list[tuple[int, int]] = []
        for vn, vt in verses:
            m = _SHLOKA_MARKER_RE.match(vt)
            if m:
                shloka_pairs.append((vn, int(m.group(1))))
                vt = vt[m.end():]
            labeled_lines.append(f"[{book_code}.{section_number}.{vn}] {vt}")
            clean_lines.append(vt)
        labeled_text = "\n".join(labeled_lines)

        # Clean text (for embeddings — no labels). The section title and its
        # English gloss lead the text so both dense and BM25 retrieval can match
        # a child's plain-English wording ("war", "hesitate") against a
        # Sanskrit-titled section — see SECTION_GLOSS.
        body = "\n".join(clean_lines)
        gloss = section_gloss(book, section_number)
        header = f"{section_name} — {gloss}." if gloss else section_name
        clean_text = f"{header}\n{body}" if header else body

        shloka_segments: list[tuple[int, int, int]] = []
        for sarga, shloka in shloka_pairs:
            if shloka_segments and shloka_segments[-1][0] == sarga:
                s, lo, hi = shloka_segments[-1]
                shloka_segments[-1] = (s, min(lo, shloka), max(hi, shloka))
            else:
                shloka_segments.append((sarga, shloka, shloka))

        # Tag from the verse body, NOT the glossed clean_text: the gloss names
        # characters and themes ("Abhimanyu's death", "Arjuna's despondency"),
        # so tagging off it would mark every chunk in a section as being about
        # them — poisoning the very metadata the character-boost retrieval and
        # the quiz's character questions depend on.
        characters  = self._find_characters(body, book)
        topics      = self._find_topics(body)
        token_count = max(1, len(clean_text) // 4)
        citation    = self._build_citation(book, section_number, section_name, verse_start, verse_end, shloka_segments)
        inline_ref  = self._build_inline_ref(book_code, section_number, verse_start, verse_end)
        # Hash the BODY, not clean_text: clean_text now leads with a per-section
        # gloss header, and make_id only hashes the first 60 chars — so every
        # chunk in a section produced the same id and 11,287 chunks collapsed to
        # 3,166 on ingest.
        chunk_id    = Chunk.make_id(book, section_number, verse_start, body)

        return Chunk(
            chunk_id=chunk_id,
            text=labeled_text,
            clean_text=clean_text,
            book=book,
            section_number=section_number,
            section_name=section_name,
            verse_start=verse_start,
            verse_end=verse_end,
            characters=characters,
            topics=topics,
            token_count=token_count,
            source_citation=citation,
            inline_ref=inline_ref,
        )

    @staticmethod
    def _find_characters(text: str, book: Book) -> list[str]:
        norm = _strip_diacritics(text).lower()
        found = []
        for c in CHARACTERS.get(book, []):
            if re.search(_character_pattern(c), norm):
                found.append(c)
        return found

    @staticmethod
    def _find_topics(text: str) -> list[str]:
        lower = text.lower()
        return [t for t, kws in TOPICS.items() if any(k in lower for k in kws)]

    @staticmethod
    def _build_citation(
        book: Book, sec_num: int, sec_name: str,
        vs: int | None, ve: int | None,
        shloka_segments: list[tuple[int, int, int]] | None = None,
    ) -> str:
        label = {
            Book.BHAGAVAD_GITA: "Bhagavad Gita",
            Book.MAHABHARATA:   "Mahabharata",
            Book.RAMAYANA:      "Ramayana",
        }[book]
        unit = {
            Book.BHAGAVAD_GITA: "Chapter",
            Book.MAHABHARATA:   "Parva",
            Book.RAMAYANA:      "Kanda",
        }[book]
        extras = []
        if book == Book.RAMAYANA and shloka_segments:
            # One "Sarga N, Shlokas A–B" clause per sarga the chunk touches
            # (usually just one — see shloka_segments' construction) rather
            # than a single flattened min/max, since shloka numbers reset at
            # every sarga and a flat range across two sargas would name
            # shlokas that don't exist in either one.
            parts = []
            for sarga, lo, hi in shloka_segments:
                rng = f"Shloka {lo}" if lo == hi else f"Shlokas {lo}–{hi}"
                parts.append(f"Sarga {sarga}, {rng}")
            extras.append("; ".join(parts))
        elif book == Book.RAMAYANA and vs is not None:
            extras.append(f"Sarga {vs}" if vs == ve else f"Sargas {vs}–{ve}")
        elif vs is not None:
            extras.append(f"Shloka {vs}" if vs == ve else f"Shlokas {vs}–{ve}")
        verse_str = f", {', '.join(extras)}" if extras else ""
        return f"{label} — {sec_name} ({unit} {sec_num}){verse_str}"

    @staticmethod
    def _build_inline_ref(book_code: str, sec_num: int, vs: int | None, ve: int | None) -> str:
        if vs is None:
            return f"{book_code}.{sec_num}"
        if vs == ve:
            return f"{book_code}.{sec_num}.{vs}"
        return f"{book_code}.{sec_num}.{vs}-{ve}"