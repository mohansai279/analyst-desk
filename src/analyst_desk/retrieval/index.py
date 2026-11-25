"""Retriever: BM25 + dense (optional) fused with RRF, optional query analysis filters and reranker."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .bm25 import BM25
from .fusion import rrf
from .query import QueryAnalyzer


class Retriever:
    def __init__(self, passages_path: Path, analyzer: QueryAnalyzer | None = None,
                 embeddings: np.ndarray | None = None, embedder=None, reranker=None):
        self.passages = [json.loads(l) for l in Path(passages_path).open(encoding="utf-8")]
        self.ids = [p["passage_id"] for p in self.passages]
        # prefix every passage with company + year + section so the filing identity is searchable
        docs = [f'{p["company"]} {p["year"]} item {p["item"]} {p["text"]}' for p in self.passages]
        self.bm25 = BM25(docs)
        self.company = np.array([p["company"] for p in self.passages])
        self.year = np.array([p["year"] for p in self.passages])
        self.item = np.array([p["item"] for p in self.passages])
        self.kind = np.array([p["kind"] for p in self.passages])
        self.analyzer, self.emb, self.embedder, self.reranker = analyzer, embeddings, embedder, reranker

    def _mask(self, a, filters: bool, tables: bool):
        m = np.ones(len(self.passages), dtype=bool)
        if filters:
            if a.companies: m &= np.isin(self.company, a.companies)
            if a.years: m &= np.isin(self.year, a.years)
        if tables and a.metric: m &= self.kind == "table"
        return m if not m.all() else None

    def search(self, q: str, k: int = 5, analyze: bool = True, dense: bool = True, rerank: bool = False,
               pool: int = 100, filters: bool = True, expand: bool = True, tables: bool = True,
               company: str | None = None, year: int | None = None, item: str | None = None) -> list[dict]:
        """analyze=False is the plain baseline. With analyze=True the individual steps (filters / expand / tables)
        can be switched off for ablation."""
        a = self.analyzer.analyze(q) if (analyze and self.analyzer) else None
        mask = self._mask(a, filters, tables) if a else None
        if company or year or item:               # explicit caller filters are hard masks, applied before ranking
            ex = np.ones(len(self.passages), dtype=bool)
            if company: ex &= self.company == company.upper()
            if year: ex &= self.year == year
            if item: ex &= self.item == item
            mask = ex if mask is None else (mask & ex)
        bq = f"{q} {a.expansion}" if (a and expand) else q
        lists = [self.bm25.top(bq, pool, mask)]
        if dense and self.emb is not None and self.embedder is not None:
            s = self.emb @ self.embedder.embed([q])[0].astype(self.emb.dtype)
            if mask is not None: s = np.where(mask, s, -9)
            pl = min(pool, len(s) - 1)
            idx = np.argpartition(-s, pl)[:pl]
            lists.append([int(i) for i in idx[np.argsort(-s[idx])] if s[i] > -9])
        order = rrf(lists) if len(lists) > 1 else lists[0]
        if rerank and self.reranker is not None:
            head = order[:50]
            r = self.reranker.rerank(q, [self.passages[i]["text"] for i in head])
            order = [head[i] for i in r] + order[50:]
        return [self.passages[i] for i in order[:k]]
