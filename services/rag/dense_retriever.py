import numpy as np
from sklearn.metrics.pairwise import cosine_similarity
from sentence_transformers import SentenceTransformer

from services.rag import Document

CHUNK_SIZE = 512   # words (approximates tokens; true token count varies by tokenizer)
CHUNK_OVERLAP = 64  # words
DEFAULT_MODEL = "all-MiniLM-L6-v2"


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    words = text.split()
    if not words:
        return [text]
    chunks: list[str] = []
    start = 0
    while start < len(words):
        end = min(start + chunk_size, len(words))
        chunks.append(" ".join(words[start:end]))
        if end == len(words):
            break
        start += chunk_size - overlap
    return chunks


class DenseRetriever:
    def __init__(
        self,
        documents: list[Document],
        model=None,
        model_name: str = DEFAULT_MODEL,
    ):
        self.model = model if model is not None else SentenceTransformer(model_name)
        self._chunks: list[Document] = []
        self._embeddings: np.ndarray | None = None
        self._build_index(documents)

    def _build_index(self, documents: list[Document]) -> None:
        for doc in documents:
            for i, chunk in enumerate(chunk_text(doc.text)):
                self._chunks.append(
                    Document(
                        doc_id=f"{doc.doc_id}::chunk{i}",
                        text=chunk,
                        source=doc.source,
                    )
                )
        texts = [c.text for c in self._chunks]
        self._embeddings = self.model.encode(
            texts, convert_to_numpy=True, show_progress_bar=False
        )

    def retrieve(self, query: str, top_k: int = 50) -> list[tuple[Document, float]]:
        if not self._chunks:
            return []
        q_emb = self.model.encode([query], convert_to_numpy=True, show_progress_bar=False)
        sims = cosine_similarity(q_emb, self._embeddings)[0]
        ranked = sorted(enumerate(sims), key=lambda x: x[1], reverse=True)[:top_k]
        return [(self._chunks[i], float(s)) for i, s in ranked]
