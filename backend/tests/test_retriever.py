"""
tests/test_retriever.py — Unit tests for rag/retriever.py::HybridRetriever's
dense/BM25 merge-and-rank logic (alpha weighting, book-filter boosting,
dedup-by-chunk-id, top-k limiting). No Qdrant/BM25 network or index-build
involved — qdrant/groq are plain mocks, and `_bm25`/`_docs` are set directly
where a test needs deterministic sparse scores, bypassing `_build_bm25()`
(which is exercised for real by db/qdrant_store.py's own contract, not
re-tested here).
"""
from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from rag.retriever import HybridRetriever


def make_retriever(alpha: float = 0.6, top_k: int = 20):
    qdrant = MagicMock()
    qdrant.scroll_all.return_value = []  # BM25 disabled unless a test overrides _bm25/_docs
    groq = MagicMock()
    groq.embed_query.return_value = [0.1, 0.2, 0.3]
    retriever = HybridRetriever(qdrant=qdrant, groq=groq, alpha=alpha, top_k=top_k)
    return retriever, qdrant, groq


def dense_doc(chunk_id: str, score: float, book: str = "bhagavad_gita") -> dict:
    return {
        "chunk_id": chunk_id, "score": score, "book": book,
        "text": f"text for {chunk_id}", "section_name": "Chapter 1", "section_number": 1,
        "characters": [], "topics": [], "source_citation": f"cite-{chunk_id}", "inline_ref": "",
    }


class TestAlphaWeighting:
    def test_hybrid_score_combines_dense_and_bm25_by_alpha(self):
        retriever, qdrant, groq = make_retriever(alpha=0.6)
        qdrant.search.return_value = [dense_doc("a", 0.8)]
        # Bypass _build_bm25(): pre-set a fake sparse index scoring doc "a" at 5.0.
        retriever._bm25 = MagicMock()
        retriever._bm25.get_scores.return_value = [5.0]
        retriever._docs = [dense_doc("a", 0.0)]

        chunks = retriever.retrieve(query="Who is Arjuna?")
        assert len(chunks) == 1
        chunk = chunks[0]
        assert chunk.dense_score == pytest.approx(0.8)
        assert chunk.bm25_score == pytest.approx(1.0)  # normalized by its own max
        assert chunk.hybrid_score == pytest.approx(0.6 * 0.8 + 0.4 * 1.0)

    def test_high_alpha_ranks_dense_leader_first(self):
        retriever, qdrant, groq = make_retriever(alpha=0.9)
        qdrant.search.return_value = [dense_doc("a", 0.8), dense_doc("b", 0.95)]
        retriever._bm25 = MagicMock()
        retriever._bm25.get_scores.return_value = [5.0, 0.0]
        retriever._docs = [dense_doc("a", 0.0), dense_doc("b", 0.0)]

        chunks = retriever.retrieve(query="q")
        assert chunks[0].chunk_id == "b"  # highest dense score wins when alpha is high

    def test_low_alpha_ranks_bm25_leader_first(self):
        retriever, qdrant, groq = make_retriever(alpha=0.1)
        qdrant.search.return_value = [dense_doc("a", 0.8), dense_doc("b", 0.95)]
        retriever._bm25 = MagicMock()
        retriever._bm25.get_scores.return_value = [5.0, 0.0]
        retriever._docs = [dense_doc("a", 0.0), dense_doc("b", 0.0)]

        chunks = retriever.retrieve(query="q")
        assert chunks[0].chunk_id == "a"  # highest bm25 score wins when alpha is low


class TestBookFilter:
    def test_book_filter_boosts_matching_book_by_30_percent(self):
        retriever, qdrant, groq = make_retriever(alpha=0.6)
        qdrant.search.return_value = [
            dense_doc("a", 0.5, book="bhagavad_gita"),
            dense_doc("b", 0.5, book="mahabharata"),
        ]
        chunks = retriever.retrieve(query="q", book_filter="bhagavad_gita")
        by_id = {c.chunk_id: c for c in chunks}
        assert by_id["a"].dense_score == pytest.approx(0.5 * 1.3)
        assert by_id["b"].dense_score == pytest.approx(0.5)

    def test_no_book_filter_leaves_scores_unboosted(self):
        retriever, qdrant, groq = make_retriever(alpha=0.6)
        qdrant.search.return_value = [dense_doc("a", 0.5, book="bhagavad_gita")]
        chunks = retriever.retrieve(query="q", book_filter=None)
        assert chunks[0].dense_score == pytest.approx(0.5)


class TestMergeAndRank:
    def test_dedups_chunk_present_in_both_dense_and_bm25(self):
        retriever, qdrant, groq = make_retriever(alpha=0.6)
        qdrant.search.return_value = [dense_doc("a", 0.5)]
        retriever._bm25 = MagicMock()
        retriever._bm25.get_scores.return_value = [3.0]
        retriever._docs = [dense_doc("a", 0.0)]

        chunks = retriever.retrieve(query="q")
        assert len(chunks) == 1
        assert chunks[0].chunk_id == "a"

    def test_top_k_limits_returned_chunks(self):
        retriever, qdrant, groq = make_retriever(alpha=0.6, top_k=2)
        qdrant.search.return_value = [dense_doc(str(i), i / 10) for i in range(5)]
        chunks = retriever.retrieve(query="q")
        assert len(chunks) == 2
        assert chunks[0].chunk_id == "4"
        assert chunks[1].chunk_id == "3"

    def test_explicit_top_k_overrides_constructor_default(self):
        retriever, qdrant, groq = make_retriever(alpha=0.6, top_k=20)
        qdrant.search.return_value = [dense_doc(str(i), i / 10) for i in range(5)]
        chunks = retriever.retrieve(query="q", top_k=1)
        assert len(chunks) == 1
        assert chunks[0].chunk_id == "4"
