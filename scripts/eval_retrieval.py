"""Recall@5 on the labelled set, before/after the query-analysis change (and dense / rerank when available).
   python scripts/eval_retrieval.py [golden.jsonl] [--dense] [--rerank]"""
import json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from analyst_desk import config
from analyst_desk.retrieval import Retriever, QueryAnalyzer


def load_retriever(dense=False, rerank=False):
    cfg = config.load()
    tickers = [t for g in cfg["companies"].values() for t in g]
    an = QueryAnalyzer(tickers, ROOT / "data/edgar_cache/company_tickers.json")
    emb = embedder = rr = None
    if dense:
        from analyst_desk.retrieval.embed import Embedder
        import numpy as np
        shards = sorted((ROOT / "data/index").glob("emb_*.npy"))
        emb = np.concatenate([np.load(s) for s in shards]); embedder = Embedder()
    if rerank:
        from analyst_desk.retrieval.rerank import Reranker
        rr = Reranker()
        if not rr.ok: print("reranker unavailable:", rr.error); rr = None
    return Retriever(ROOT / "data/passages.jsonl", an, emb, embedder, rr)


def recall_at_k(R, golden, k=5, **kw):
    hit = 0; per = []
    for g in golden:
        got = {p["passage_id"] for p in R.search(g["query"], k=k, **kw)}
        ok = bool(got & set(g["gold"])); hit += ok; per.append((g["qid"], ok))
    return hit / len(golden), per


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    golden = [json.loads(l) for l in open(args[0] if args else ROOT / "evals/retrieval/golden.jsonl")]
    dense, rerank = "--dense" in sys.argv, "--rerank" in sys.argv
    R = load_retriever(dense, rerank)
    rows = [("BM25 only, no query analysis (before)", dict(analyze=False, dense=False)),
            ("  + company/year filters", dict(analyze=True, dense=False, expand=False, tables=False)),
            ("  + metric query expansion", dict(analyze=True, dense=False, tables=False)),
            ("  + table-intent filter (after)", dict(analyze=True, dense=False))]
    if dense:
        rows += [("Hybrid RRF, no analysis", dict(analyze=False, dense=True)), ("Hybrid RRF + analysis", dict(analyze=True, dense=True))]
    if rerank:
        rows += [("Hybrid + analysis + rerank", dict(analyze=True, dense=dense, rerank=True))]
    print(f"{len(golden)} labelled queries, {len({g['company'] for g in golden})} companies\n")
    out = {}
    for name, kw in rows:
        t = time.time(); r, per = recall_at_k(R, golden, **kw); out[name] = r
        print(f"{name:40s} recall@5 = {r:6.1%}   ({time.time()-t:.1f}s)")
    (ROOT / "evals/retrieval/results.json").write_text(json.dumps(out, indent=2))
