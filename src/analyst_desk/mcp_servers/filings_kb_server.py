"""MCP server `filings-kb` (READ-only): hybrid search over 10-K items and tables.

BM25 + dense embeddings fused with RRF, query analysis (company / year / metric intent), optional cross-encoder rerank.
If data/index/ has no embeddings yet it runs BM25 + query analysis only (still works, lower recall).
Passages come from ingestion/ as JSONL: {passage_id, company, year, period_end, item, kind, text}.
"""
import os
import sys
import threading
import time
from pathlib import Path

import numpy as np
from fastmcp import FastMCP

from analyst_desk import config
from analyst_desk.retrieval import QueryAnalyzer, Retriever

mcp = FastMCP("filings-kb")
_R: Retriever | None = None
_LOCK = threading.Lock()      # parallel researchers/eval workers must share ONE index, not build one each


DENSE = True      # the web app sets this False in free/local modes: query embeddings are a paid call (BM25 + query analysis still work)


def _retriever() -> Retriever | None:
    global _R
    with _LOCK:
        return _retriever_locked()


def _retriever_locked() -> Retriever | None:
    global _R
    if _R is None:
        path = config.ROOT / "data" / "passages.jsonl"
        if not path.exists():
            return None
        t0 = time.time(); print('  [kb] loading passages + building BM25 index (one-time, ~1 min)...', file=sys.stderr, flush=True)
        cfg = config.load()
        tickers = [t for g in cfg["companies"].values() for t in g]
        an = QueryAnalyzer(tickers, config.ROOT / "data/edgar_cache/company_tickers.json")
        shards = sorted((config.ROOT / "data/index").glob("emb_*.npy"))
        emb = embedder = rr = None
        if shards:
            from analyst_desk.retrieval.embed import Embedder
            emb = np.concatenate([np.load(s) for s in shards]); embedder = Embedder()
        try:
            if os.environ.get('ANALYST_RERANK') != '1':
                raise RuntimeError('reranker is opt-in (set ANALYST_RERANK=1)')
            from analyst_desk.retrieval.rerank import Reranker
            rr = Reranker(); rr = rr if rr.ok else None
        except Exception:
            rr = None
        _R = Retriever(path, an, emb, embedder, rr)
        print(f"  [kb] ready in {time.time() - t0:.0f}s  dense={'on' if emb is not None else 'off'}  rerank={'on' if rr else 'off'}", file=sys.stderr, flush=True)
    return _R


@mcp.tool(annotations={"readOnlyHint": True})
def search(query: str, company: str | None = None, year: int | None = None, item: str | None = None, k: int = 5) -> dict:
    """Search 10-K passages. Optional explicit filters: company (ticker), fiscal year, item (e.g. '1A', '7'). Returns passages with IDs."""
    R = _retriever()
    if R is None:
        return {"ok": False, "error": "EmptyIndex", "message": "no passages ingested yet"}
    hits = R.search(query, k=k, dense=R.emb is not None and DENSE, rerank=R.reranker is not None, company=company, year=year, item=item)
    return {"ok": True, "hits": hits}


@mcp.tool(annotations={"readOnlyHint": True})
def get_passage(passage_id: str) -> dict:
    """Fetch one passage by ID (used by the critic to verify a claim against its cited passage)."""
    R = _retriever()
    if R is None:
        return {"ok": False, "error": "EmptyIndex", "message": "no passages ingested yet"}
    for p in R.passages:
        if p["passage_id"] == passage_id:
            return {"ok": True, "passage": p}
    return {"ok": False, "error": "NotFound", "message": passage_id}


if __name__ == "__main__":
    mcp.run()
