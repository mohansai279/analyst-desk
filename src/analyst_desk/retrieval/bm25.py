"""Fast BM25 over a sparse matrix. Scores all documents (or a metadata-filtered subset) in milliseconds."""
from __future__ import annotations

import re
from collections import Counter

import numpy as np
from scipy import sparse

# words, and numbers kept whole with their commas/decimals ("128,528", "44.6"), so numeric lookups can match table cells
TOKEN_RE = re.compile(r"[a-z]+|\d[\d,]*(?:\.\d+)?")


def tokenize(text: str) -> list[str]:
    return [t.rstrip(",.") for t in TOKEN_RE.findall(text.lower())]


class BM25:
    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75):
        vocab: dict[str, int] = {}
        rows, cols, vals = [], [], []
        lens = np.zeros(len(docs), dtype=np.float32)
        for i, d in enumerate(docs):
            toks = tokenize(d)
            lens[i] = len(toks)
            for t, c in Counter(toks).items():
                j = vocab.setdefault(t, len(vocab))
                rows.append(i); cols.append(j); vals.append(c)
        n = len(docs)
        tf = sparse.csr_matrix((vals, (rows, cols)), shape=(n, len(vocab)), dtype=np.float32).tocsc()
        df = np.diff(tf.indptr)
        self.idf = np.log(1 + (n - df + 0.5) / (df + 0.5)).astype(np.float32)
        avg = lens.mean() or 1.0
        # precompute the saturated tf part per (doc, term)
        tf = tf.tocoo()
        denom = tf.data + k1 * (1 - b + b * lens[tf.row] / avg)
        w = tf.data * (k1 + 1) / denom
        self.w = sparse.csc_matrix((w.astype(np.float32), (tf.row, tf.col)), shape=tf.shape)
        self.vocab, self.n = vocab, n

    def scores(self, query: str, mask: np.ndarray | None = None) -> np.ndarray:
        s = np.zeros(self.n, dtype=np.float32)
        for t in set(tokenize(query)):
            j = self.vocab.get(t)
            if j is not None:
                col = self.w.getcol(j)
                s[col.indices] += col.data * self.idf[j]
        if mask is not None:
            s = np.where(mask, s, -1.0)
        return s

    def top(self, query: str, k: int, mask: np.ndarray | None = None) -> list[int]:
        s = self.scores(query, mask)
        idx = np.argpartition(-s, min(k, self.n - 1))[:k]
        return [int(i) for i in idx[np.argsort(-s[idx])] if s[i] > 0]
