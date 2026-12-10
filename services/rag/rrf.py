from services.rag import Document

RRF_K = 60  # constant per CLAUDE.md


def reciprocal_rank_fusion(
    results_a: list[tuple[Document, float]],
    results_b: list[tuple[Document, float]],
    k: int = RRF_K,
) -> list[tuple[Document, float]]:
    """Fuse two ranked lists using Reciprocal Rank Fusion (k=60).

    score(d) = sum_over_lists( 1 / (k + rank + 1) )
    rank is 0-indexed within each list.
    """
    scores: dict[str, float] = {}
    doc_map: dict[str, Document] = {}

    for rank, (doc, _) in enumerate(results_a):
        scores[doc.doc_id] = scores.get(doc.doc_id, 0.0) + 1.0 / (k + rank + 1)
        doc_map[doc.doc_id] = doc

    for rank, (doc, _) in enumerate(results_b):
        scores[doc.doc_id] = scores.get(doc.doc_id, 0.0) + 1.0 / (k + rank + 1)
        doc_map[doc.doc_id] = doc

    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return [(doc_map[doc_id], score) for doc_id, score in ranked]
