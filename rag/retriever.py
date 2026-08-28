"""
rag/retriever.py — Hybrid dense + BM25 retriever.

FIX 5: Removed book filter from dense search so ALL books are searched.
        Previously the filter was too strict — only the selected book
        was searched, so Mahabharata/Ramayana chunks were never returned
        when the student hadn't explicitly set a book filter.
"""
from __future__ import annotations
import logging
import pickle
import re
from dataclasses import dataclass
from pathlib import Path
from groq_client.client import GroqClient
from db.qdrant_store import QdrantStore

logger = logging.getLogger(__name__)

# Building BM25 means scrolling the whole collection out of Qdrant Cloud —
# measured at ~92s for 9,676 chunks, paid on every process start, by every
# worker independently. The index is cached here and reloaded instead, keyed
# on (collection, chunk count) so it self-invalidates after a re-ingest.
BM25_CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / ".cache"

# Character-aware retrieval. The Mahabharata outweighs the Ramayana ~4:1 in chunk
# count (7,599 vs 1,924), and generic "list of names" passages in Anushasana/Shanti
# Parva score well against any "who is X?" question — so Ramayana-only figures
# (Hanuman, Ravana, Sita) were landing at rank 6, just under the top-5 cutoff.
# Rather than reweighting whole books, we use the per-chunk `characters` tags the
# chunker already writes (and Qdrant already indexes) to pull in and boost chunks
# genuinely about the character being asked about.
CHARACTER_BOOST = 1.35
MAX_QUERY_CHARACTERS = 2      # bounded: at most 2 extra filtered searches per query

_CHAR_INDEX: dict[str, str] | None = None


def _character_index() -> dict[str, str]:
    """lowercase name -> canonical name, from the chunker's own registry.

    Imported rather than re-declared: a divergent second copy of the character
    list is the exact pattern that produced the source-data corruption.
    """
    global _CHAR_INDEX
    if _CHAR_INDEX is None:
        try:
            from ingestion.chunker import CHARACTERS
        except Exception:
            logger.warning("Could not load CHARACTERS registry — character boost disabled")
            _CHAR_INDEX = {}
            return _CHAR_INDEX
        idx: dict[str, str] = {}
        for names in CHARACTERS.values():
            for n in names:
                idx.setdefault(n.lower(), n)
        _CHAR_INDEX = idx
    return _CHAR_INDEX


def characters_in_query(query: str) -> list[str]:
    """Canonical character names named in the query.

    Word-boundary matched so "Rama" doesn't fire on "Ramayana" and "Sita"
    doesn't fire inside a longer word.
    """
    idx = _character_index()
    if not idx:
        return []
    q = query.lower()
    found = [canon for low, canon in idx.items() if re.search(rf"\b{re.escape(low)}\b", q)]
    # longest first: prefer "Abhimanyu" over an incidental short match
    found.sort(key=len, reverse=True)
    return found[:MAX_QUERY_CHARACTERS]


@dataclass
class RetrievedChunk:
    chunk_id:        str
    text:            str
    book:            str
    section_name:    str
    section_number:  int
    verse_start:     int | None
    verse_end:       int | None
    characters:      list[str]
    topics:          list[str]
    source_citation: str
    inline_ref:      str
    dense_score:     float
    bm25_score:      float
    hybrid_score:    float


class HybridRetriever:
    """
    Two-stage retrieval:
      1. Dense  — Qdrant vector search with optional book filter
      2. Sparse — BM25 over all stored chunks
      3. Merge  — weighted hybrid score
    """

    def __init__(
        self,
        qdrant: QdrantStore,
        groq: GroqClient,
        alpha: float = 0.6,
        top_k: int = 20,
    ):
        self.qdrant = qdrant
        self.groq   = groq
        self.alpha  = alpha
        self.top_k  = top_k
        self._bm25  = None
        self._docs  = []    # raw payloads for BM25

    # ── BM25 index ────────────────────────────────────────────────

    def _cache_path(self, chunk_count: int) -> Path:
        collection = getattr(self.qdrant, "collection_name", "default")
        return BM25_CACHE_DIR / f"bm25_{collection}_{chunk_count}.pkl"

    def _remote_chunk_count(self) -> int | None:
        try:
            return int(self.qdrant.get_stats().get("total_chunks", 0)) or None
        except Exception:
            logger.warning("Could not read Qdrant stats — skipping BM25 cache", exc_info=True)
            return None

    def _build_bm25(self):
        """Load the BM25 index from disk, or build it from Qdrant and cache it."""
        try:
            from rank_bm25 import BM25Okapi
        except ImportError:
            logger.warning("rank_bm25 not installed — BM25 disabled")
            return

        count = self._remote_chunk_count()

        # Any change to the corpus changes the count, which changes the filename,
        # so a stale index is never silently reused after a re-ingest.
        if count:
            cache = self._cache_path(count)
            if cache.exists():
                try:
                    with cache.open("rb") as fh:
                        payload = pickle.load(fh)
                    self._docs = payload["docs"]
                    self._bm25 = payload["bm25"]
                    logger.info(f"BM25 index loaded from cache: {len(self._docs):,} documents")
                    return
                except Exception:
                    logger.warning(f"BM25 cache at {cache} unreadable — rebuilding", exc_info=True)

        logger.info("Building BM25 index from Qdrant… (first run for this corpus)")
        all_docs = self.qdrant.scroll_all()   # returns list of payloads
        if not all_docs:
            logger.warning("Qdrant returned 0 documents — BM25 index empty")
            return

        self._docs = all_docs
        tokenized  = [
            (d.get("clean_text") or d.get("text", "")).lower().split()
            for d in all_docs
        ]
        self._bm25 = BM25Okapi(tokenized)
        logger.info(f"BM25 index built: {len(all_docs)} documents")

        try:
            BM25_CACHE_DIR.mkdir(parents=True, exist_ok=True)
            cache = self._cache_path(count or len(all_docs))
            tmp = cache.with_suffix(".tmp")
            with tmp.open("wb") as fh:
                pickle.dump({"docs": self._docs, "bm25": self._bm25}, fh,
                            protocol=pickle.HIGHEST_PROTOCOL)
            tmp.replace(cache)  # atomic, so a crash mid-write can't leave a torn cache
            logger.info(f"BM25 index cached to {cache.name}")
            # Drop superseded caches for this collection — each is ~96MB at this
            # corpus size, so leaving one behind per re-ingest bloats the disk fast.
            collection = getattr(self.qdrant, "collection_name", "default")
            for old in BM25_CACHE_DIR.glob(f"bm25_{collection}_*.pkl"):
                if old != cache:
                    old.unlink(missing_ok=True)
                    logger.info(f"removed stale BM25 cache {old.name}")
        except Exception:
            logger.warning("Could not write BM25 cache — will rebuild next start", exc_info=True)

    # ── Main retrieval ────────────────────────────────────────────

    def retrieve(
        self,
        query: str,
        book_filter: str | None = None,
        top_k: int | None = None,
    ) -> list[RetrievedChunk]:
        k = top_k or self.top_k

        # Embed query
        query_vec = self.groq.embed_query(query)

        # ── Dense retrieval ──────────────────────────────────────
        # IMPORTANT: search ALL books first, then apply book filter after merge.
        # Filtering before retrieval means Mahabharata/Ramayana are skipped
        # when no explicit filter is set but the answer lives in those books.
        dense_results = self.qdrant.search(
            query_vector=query_vec,
            top_k=k * 2,           # retrieve more candidates before filtering
            book_filter=None,      # NO pre-filter — let all books compete
        )

        # If a specific book is selected, boost that book's results
        # instead of hard-filtering (so related passages still surface)
        if book_filter:
            for r in dense_results:
                if r.get("book") == book_filter:
                    r["score"] = r.get("score", 0) * 1.3  # 30% boost

        # ── BM25 retrieval ───────────────────────────────────────
        if self._bm25 is None:
            self._build_bm25()

        bm25_results: list[dict] = []
        if self._bm25 and self._docs:
            tokens = query.lower().split()
            scores = self._bm25.get_scores(tokens)
            top_idx = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
            for idx in top_idx:
                doc = self._docs[idx].copy()
                doc["score"]     = float(scores[idx])
                doc["chunk_id"]  = doc.get("chunk_id", str(idx))
                bm25_results.append(doc)

        # ── Character-targeted retrieval ─────────────────────────
        # A plain dense+BM25 pass can rank a character's own book below the
        # cutoff entirely (measured: "Who is Hanuman?" put Ramayana at rank 6),
        # so chunks tagged with the named character are fetched explicitly and
        # merged in. This guarantees they're in the pool to be boosted below.
        query_characters = characters_in_query(query)
        for name in query_characters:
            try:
                dense_results += self.qdrant.search(
                    query_vector=query_vec,
                    top_k=k,
                    book_filter=None,
                    character_filter=name,
                )
            except Exception:
                logger.warning(f"Character-filtered search failed for {name!r}", exc_info=True)

        # ── Merge ────────────────────────────────────────────────
        by_id: dict[str, dict] = {}

        for r in dense_results:
            cid = r.get("chunk_id", "")
            if cid not in by_id:
                by_id[cid] = dict(r, dense_score=r.get("score", 0), bm25_score=0.0)
            else:
                by_id[cid]["dense_score"] = max(by_id[cid]["dense_score"], r.get("score", 0))

        max_bm25 = max((r.get("score", 0) for r in bm25_results), default=1.0) or 1.0
        for r in bm25_results:
            cid        = r.get("chunk_id", "")
            norm_score = r.get("score", 0) / max_bm25
            if cid not in by_id:
                by_id[cid] = dict(r, dense_score=0.0, bm25_score=norm_score)
            else:
                by_id[cid]["bm25_score"] = max(by_id[cid].get("bm25_score", 0), norm_score)

        # ── Score and rank ───────────────────────────────────────
        wanted = {c.lower() for c in query_characters}
        chunks = []
        for r in by_id.values():
            hybrid = self.alpha * r["dense_score"] + (1 - self.alpha) * r["bm25_score"]
            # Boost chunks actually tagged with the character being asked about,
            # so a passage genuinely about Hanuman outranks a generic list of names
            # that merely scores well against "who is …?".
            if wanted and {c.lower() for c in (r.get("characters") or [])} & wanted:
                hybrid *= CHARACTER_BOOST
            chunks.append(RetrievedChunk(
                chunk_id=r.get("chunk_id", ""),
                text=r.get("text", ""),
                book=r.get("book", ""),
                section_name=r.get("section_name", ""),
                section_number=int(r.get("section_number", 0)),
                verse_start=r.get("verse_start"),
                verse_end=r.get("verse_end"),
                characters=r.get("characters", []),
                topics=r.get("topics", []),
                source_citation=r.get("source_citation", ""),
                inline_ref=r.get("inline_ref", ""),
                dense_score=r["dense_score"],
                bm25_score=r["bm25_score"],
                hybrid_score=hybrid,
            ))

        chunks.sort(key=lambda c: c.hybrid_score, reverse=True)
        return chunks[:k]