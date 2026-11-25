"""E4b: table-aware chunks vs plain-text chunks, recall@5 with BM25 (offline, no API key).
Plain variant = the SAME filings with tables flattened into running text (pipes and row breaks removed) and re-cut into <=1800-char chunks,
so number-in-a-row structure is lost, as a plain-text parser would lose it. Gold for the plain variant: a chunk of the right filing where the
concept's row label appears within 120 characters before the reported number (row proximity, since rows no longer exist).
Gold for the table-aware variant is the existing XBRL-derived label set (exact row). Both come from XBRL values, not from a retriever.
Usage: python scripts/ablate_chunking.py"""
import json, re, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "evals/retrieval"))
from make_golden import CONCEPTS, fmt
from analyst_desk import config
from analyst_desk.retrieval import Retriever, QueryAnalyzer

def flatten(p):
    t = re.sub(r"\s*\|\s*", " ", p["text"]); return re.sub(r"\s+", " ", t).strip()

def chunks(text, n=1800):
    out, cur = [], ""
    for w in text.split(" "):
        if len(cur) + len(w) + 1 > n and cur: out.append(cur); cur = w
        else: cur = (cur + " " + w).strip()
    return out + ([cur] if cur else [])

def main():
    ps = [json.loads(l) for l in open(ROOT / "data/passages.jsonl", encoding="utf-8")]
    plain = []
    for p in ps:
        for i, c in enumerate(chunks(flatten(p))):
            plain.append({**p, "kind": "text", "text": c, "passage_id": f"{p['passage_id']}#p{i}"})
    tmp = Path(tempfile.mkdtemp()) / "plain.jsonl"
    tmp.write_text("\n".join(json.dumps(x) for x in plain) + "\n", encoding="utf-8")
    golden = [json.loads(l) for l in open(ROOT / "evals/retrieval/golden.jsonl")]
    rx_of = {t: rx for tags, _, rx in CONCEPTS for t in tags}
    cfg = config.load(); an = QueryAnalyzer([t for g in cfg["companies"].values() for t in g], ROOT / "data/edgar_cache/company_tickers.json")
    A = Retriever(ROOT / "data/passages.jsonl", an, None, None, None); B = Retriever(tmp, an, None, None, None)
    nums = lambda g: fmt(g["value"])
    by_filing = {}
    for x in plain: by_filing.setdefault((x["company"], x["year"]), []).append(x)
    res = {"queries": 0, "table_aware_full": 0, "table_aware_no_table_filter": 0, "plain_text": 0, "skipped_no_plain_gold": 0}
    for g in golden:
        rx = rx_of[g["concept"]]
        pat = [re.compile(rf"{rx}.{{0,120}}?(?<![\\d,]){re.escape(n)}(?![\\d,])", re.I) for n in nums(g)]
        gold_plain = {x["passage_id"] for x in by_filing.get((g["company"], g["year"]), []) if any(p.search(x["text"]) for p in pat)}
        if not gold_plain: res["skipped_no_plain_gold"] += 1; continue
        res["queries"] += 1
        hit = lambda R, gold, **kw: bool({p["passage_id"] for p in R.search(g["query"], k=5, **kw)} & set(gold))
        res["table_aware_full"] += hit(A, g["gold"], analyze=True)
        res["table_aware_no_table_filter"] += hit(A, g["gold"], analyze=True, tables=False)
        res["plain_text"] += hit(B, gold_plain, analyze=True, tables=False)
    n = max(res["queries"], 1)
    out = {**res, **{f"recall@5_{k}": round(res[k] / n, 3) for k in ("table_aware_full", "table_aware_no_table_filter", "plain_text")}}
    print(json.dumps(out, indent=1)); (ROOT / "evals/retrieval/chunking_ablation.json").write_text(json.dumps(out, indent=1))

if __name__ == "__main__":
    main()
