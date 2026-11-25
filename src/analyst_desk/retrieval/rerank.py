"""Cross-encoder reranker (local, CPU, via fastembed/ONNX). Falls back to 'no rerank' if unavailable."""
from __future__ import annotations


class Reranker:
    def __init__(self, model: str = "Xenova/ms-marco-MiniLM-L-6-v2"):
        self.ok = False
        try:
            from fastembed.rerank.cross_encoder import TextCrossEncoder
            self._enc = TextCrossEncoder(model_name=model)
            self.ok = True
        except Exception as e:  # not installed / model download blocked
            self.error = f"{type(e).__name__}: {e}"

    def rerank(self, query: str, docs: list[str]) -> list[int]:
        """Return indices of docs, best first."""
        if not self.ok:
            return list(range(len(docs)))
        scores = list(self._enc.rerank(query, [d[:2000] for d in docs]))
        return sorted(range(len(docs)), key=lambda i: -scores[i])


class NoRerank:
    ok = False
    def rerank(self, query: str, docs: list[str]) -> list[int]:
        return list(range(len(docs)))
