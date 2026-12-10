import numpy as np
import pytest
from unittest.mock import MagicMock, patch

from services.rag import Document
from services.rag.bm25_retriever import BM25Retriever
from services.rag.dense_retriever import DenseRetriever, chunk_text
from services.rag.rrf import reciprocal_rank_fusion, RRF_K
from services.rag.reranker import CrossEncoderReranker, THRESHOLD


# ── Helpers ───────────────────────────────────────────────────────────────────

def _docs(*texts) -> list[Document]:
    return [Document(doc_id=str(i), text=t, source="test") for i, t in enumerate(texts)]


# ══════════════════════════════════════════════════════════════════════════════
# Stage 1: BM25
# ══════════════════════════════════════════════════════════════════════════════

def test_bm25_keyword_match():
    docs = _docs(
        "anaphylaxis severe allergic reaction respiratory",
        "tablet discolouration packaging defect",
        "batch contamination LOT-00099",
    )
    r = BM25Retriever(docs)
    results = r.retrieve("anaphylaxis", top_k=3)
    assert results, "Expected at least one result"
    assert results[0][0].doc_id == "0"


def test_bm25_lot_number_match():
    docs = _docs(
        "LOT-88392 batch recall contamination",
        "adverse event dyspnea breathing",
        "tablet seal integrity failure",
    )
    r = BM25Retriever(docs)
    results = r.retrieve("LOT-88392", top_k=3)
    assert results[0][0].doc_id == "0"


def test_bm25_returns_at_most_top_k():
    docs = _docs("alpha beta", "gamma delta", "epsilon zeta", "eta theta")
    r = BM25Retriever(docs)
    results = r.retrieve("alpha beta gamma delta epsilon", top_k=2)
    assert len(results) <= 2


def test_bm25_no_match_returns_empty():
    docs = _docs("tablet discolouration", "packaging defect")
    r = BM25Retriever(docs)
    results = r.retrieve("zzzyyyxxx_no_match_term", top_k=50)
    assert results == []


def test_bm25_params_applied():
    """Verify BM25Retriever accepts custom k1/b without error.
    Uses 3 docs so IDF > 0 (BM25Okapi IDF=0 when df == N/2).
    """
    docs = _docs("anaphylaxis reaction severe", "tablet discolouration", "packaging defect seal")
    r = BM25Retriever(docs, k1=1.2, b=0.75)
    results = r.retrieve("anaphylaxis", top_k=3)
    assert len(results) >= 1
    assert results[0][0].doc_id == "0"


# ══════════════════════════════════════════════════════════════════════════════
# Stage 2: Dense (bi-encoder) — model is mocked
# ══════════════════════════════════════════════════════════════════════════════

def _mock_model(chunk_embs: np.ndarray, query_emb: np.ndarray) -> MagicMock:
    mock = MagicMock()
    mock.encode.side_effect = [chunk_embs, query_emb]
    return mock


def test_dense_synonym_match():
    """'difficulty breathing' should match the dyspnea doc via semantic similarity."""
    docs = _docs(
        "dyspnea respiratory distress shortness of breath",
        "tablet discolouration packaging defect",
    )
    # Doc 0 embedding similar to query; doc 1 dissimilar
    chunk_embs = np.array([[0.9, 0.1], [0.1, 0.9]], dtype=float)
    query_emb = np.array([[0.88, 0.12]], dtype=float)
    mock = _mock_model(chunk_embs, query_emb)

    retriever = DenseRetriever(docs, model=mock)
    results = retriever.retrieve("difficulty breathing", top_k=2)
    assert results[0][0].doc_id.startswith("0"), "Expected dyspnea doc to rank first"


def test_dense_returns_at_most_top_k():
    docs = _docs("alpha", "beta", "gamma", "delta")
    n = len(docs)
    chunk_embs = np.eye(n, dtype=float)
    query_emb = np.array([[1.0] + [0.0] * (n - 1)], dtype=float)
    mock = _mock_model(chunk_embs, query_emb)

    retriever = DenseRetriever(docs, model=mock)
    results = retriever.retrieve("alpha", top_k=2)
    assert len(results) <= 2


def test_dense_scores_are_cosine_similarity():
    """Identical query and chunk vectors should yield score ~1.0."""
    docs = _docs("exact match document")
    chunk_embs = np.array([[1.0, 0.0]], dtype=float)
    query_emb = np.array([[1.0, 0.0]], dtype=float)
    mock = _mock_model(chunk_embs, query_emb)

    retriever = DenseRetriever(docs, model=mock)
    results = retriever.retrieve("exact match", top_k=1)
    assert results[0][1] == pytest.approx(1.0, abs=1e-5)


# ── chunk_text ────────────────────────────────────────────────────────────────

def test_chunk_text_single_chunk():
    text = " ".join(["word"] * 100)
    chunks = chunk_text(text, chunk_size=512, overlap=64)
    assert len(chunks) == 1


def test_chunk_text_multiple_chunks():
    text = " ".join(["word"] * 600)
    chunks = chunk_text(text, chunk_size=512, overlap=64)
    assert len(chunks) == 2


def test_chunk_text_overlap():
    words = [str(i) for i in range(600)]
    text = " ".join(words)
    chunks = chunk_text(text, chunk_size=512, overlap=64)
    # Second chunk starts at word 448 (512 - 64)
    second_start = chunks[1].split()[0]
    assert second_start == "448"


def test_chunk_text_empty():
    chunks = chunk_text("", chunk_size=512, overlap=64)
    assert chunks == [""]


# ══════════════════════════════════════════════════════════════════════════════
# Stage 3: RRF
# ══════════════════════════════════════════════════════════════════════════════

def test_rrf_top_ranked_in_both_wins():
    doc_a, doc_b, doc_c = (Document(str(i), f"text {i}") for i in range(3))
    # doc_a ranks first in both lists → highest fused score
    results_a = [(doc_a, 1.0), (doc_b, 0.8), (doc_c, 0.5)]
    results_b = [(doc_a, 0.9), (doc_c, 0.7), (doc_b, 0.4)]
    fused = reciprocal_rank_fusion(results_a, results_b, k=60)
    assert fused[0][0].doc_id == "0"


def test_rrf_union_of_both_lists():
    doc_a = Document("a", "text a")
    doc_b = Document("b", "text b")
    doc_c = Document("c", "text c")
    results_a = [(doc_a, 1.0), (doc_b, 0.5)]
    results_b = [(doc_b, 1.0), (doc_c, 0.5)]
    fused = reciprocal_rank_fusion(results_a, results_b)
    ids = {d.doc_id for d, _ in fused}
    assert ids == {"a", "b", "c"}


def test_rrf_k60_scores():
    """Verify scores follow 1/(k+rank+1) formula with k=60."""
    doc = Document("x", "text")
    results_a = [(doc, 99.0)]
    results_b = []
    fused = reciprocal_rank_fusion(results_a, results_b, k=60)
    expected = 1.0 / (60 + 0 + 1)
    assert fused[0][1] == pytest.approx(expected, rel=1e-6)


def test_rrf_empty_inputs():
    fused = reciprocal_rank_fusion([], [], k=60)
    assert fused == []


def test_rrf_one_empty_list():
    doc = Document("a", "text")
    fused = reciprocal_rank_fusion([(doc, 1.0)], [], k=60)
    assert len(fused) == 1
    assert fused[0][0].doc_id == "a"


# ══════════════════════════════════════════════════════════════════════════════
# Stage 4: Cross-Encoder Reranker — model is mocked
# ══════════════════════════════════════════════════════════════════════════════

def _ce_reranker(raw_scores: list[float], threshold=THRESHOLD, top_k=5):
    mock_ce = MagicMock()
    mock_ce.predict.return_value = np.array(raw_scores, dtype=float)
    return CrossEncoderReranker(model=mock_ce, threshold=threshold, top_k=top_k)


def test_crossencoder_threshold_filters_low_scores():
    # sigmoid(2.0) ≈ 0.88, sigmoid(-1.0) ≈ 0.27 (below 0.40), sigmoid(0.5) ≈ 0.62
    docs = _docs("high relevance", "low relevance", "medium relevance")
    candidates = [(d, 1.0) for d in docs]
    reranker = _ce_reranker([2.0, -1.0, 0.5])
    results = reranker.rerank("query", candidates)
    ids = [d.doc_id for d, _ in results]
    assert "1" not in ids, "Low-score doc should be filtered out"
    assert "0" in ids
    assert "2" in ids


def test_crossencoder_top_k_limits_results():
    docs = _docs(*[f"doc {i}" for i in range(10)])
    candidates = [(d, 1.0) for d in docs]
    # All scores map to sigmoid > 0.40
    reranker = _ce_reranker([2.0] * 10, top_k=3)
    results = reranker.rerank("query", candidates)
    assert len(results) <= 3


def test_crossencoder_sorted_by_score_descending():
    docs = _docs("low", "high", "medium")
    candidates = [(d, 1.0) for d in docs]
    # sigmoid(0.5)≈0.62, sigmoid(3.0)≈0.95, sigmoid(1.0)≈0.73
    reranker = _ce_reranker([0.5, 3.0, 1.0])
    results = reranker.rerank("query", candidates)
    scores = [s for _, s in results]
    assert scores == sorted(scores, reverse=True)


def test_crossencoder_all_below_threshold_returns_empty():
    docs = _docs("doc a", "doc b")
    candidates = [(d, 1.0) for d in docs]
    # sigmoid(-3.0) ≈ 0.047, sigmoid(-2.0) ≈ 0.12 — both below 0.40
    reranker = _ce_reranker([-3.0, -2.0])
    results = reranker.rerank("query", candidates)
    assert results == []


def test_crossencoder_empty_candidates():
    mock_ce = MagicMock()
    reranker = CrossEncoderReranker(model=mock_ce)
    results = reranker.rerank("query", [])
    assert results == []
    mock_ce.predict.assert_not_called()


# ── Dense retriever: empty corpus ─────────────────────────────────────────────

def test_dense_empty_corpus():
    mock = MagicMock()
    mock.encode.return_value = np.zeros((0, 2), dtype=float)
    retriever = DenseRetriever([], model=mock)
    results = retriever.retrieve("any query", top_k=5)
    assert results == []
