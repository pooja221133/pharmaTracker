import numpy as np
from sentence_transformers import CrossEncoder

from services.rag import Document

THRESHOLD = 0.40
TOP_K = 5
DEFAULT_CE_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


class CrossEncoderReranker:
    def __init__(
        self,
        model=None,
        model_name: str = DEFAULT_CE_MODEL,
        threshold: float = THRESHOLD,
        top_k: int = TOP_K,
    ):
        self.model = model if model is not None else CrossEncoder(model_name)
        self.threshold = threshold
        self.top_k = top_k

    def rerank(
        self,
        query: str,
        candidates: list[tuple[Document, float]],
    ) -> list[tuple[Document, float]]:
        if not candidates:
            return []

        pairs = [(query, doc.text) for doc, _ in candidates]
        raw_scores = np.array(self.model.predict(pairs), dtype=float)
        proba_scores = _sigmoid(raw_scores)

        scored = [
            (candidates[i][0], float(proba_scores[i]))
            for i in range(len(candidates))
            if proba_scores[i] >= self.threshold
        ]
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[: self.top_k]
