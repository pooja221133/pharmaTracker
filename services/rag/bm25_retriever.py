import re
from rank_bm25 import BM25Okapi
from services.rag import Document

# Params per CLAUDE.md: k1 in [1.2, 1.5], b = 0.75
BM25_K1 = 1.4
BM25_B = 0.75


def _tokenize(text: str) -> list[str]:
    return re.findall(r"\b\w+\b", text.lower())


class BM25Retriever:
    def __init__(
        self,
        documents: list[Document],
        k1: float = BM25_K1,
        b: float = BM25_B,
    ):
        self.documents = documents
        tokenized = [_tokenize(d.text) for d in documents]
        self.index = BM25Okapi(tokenized, k1=k1, b=b)

    def retrieve(self, query: str, top_k: int = 50) -> list[tuple[Document, float]]:
        tokens = _tokenize(query)
        scores = self.index.get_scores(tokens)
        ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)[:top_k]
        return [(self.documents[i], float(s)) for i, s in ranked if s > 0]
