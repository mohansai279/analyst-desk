"""Build a labelled retrieval set from XBRL facts: gold = table passages (same filing) that contain the reported number
on a row whose label matches the concept. Labels come from XBRL, not from any retriever, so they are independent."""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from analyst_desk.retrieval.query import _alias

CONCEPTS = [  # (xbrl concepts, natural phrase, row-label regex)
    (["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"], "total revenue", r"revenue|net sales|total net"),
    (["NetIncomeLoss"], "net income", r"net income|net earnings"),
    (["OperatingIncomeLoss"], "operating income", r"operating income|income from operations"),
    (["Assets"], "total assets", r"total assets"),
    (["StockholdersEquity"], "total stockholders equity", r"equity"),
    (["NetCashProvidedByUsedInOperatingActivities"], "net cash provided by operating activities", r"operating activities"),
    (["ResearchAndDevelopmentExpense"], "research and development expense", r"research and development"),
]

def fmt(v):
    out = set()
    for div in (1e6, 1e3, 1):
        x = abs(v) / div
        if x >= 100 or div == 1:
            out.add(f"{round(x):,}")
    return out

def main(cache_dir, passages, out, tickers_json, per_company=2):
    cache = Path(cache_dir)
    tj = json.loads(Path(tickers_json).read_text())
    by_cik = {int(v["cik_str"]): v for v in tj.values()}
    ps = [json.loads(l) for l in open(passages, encoding="utf-8")]
    tables = {}
    for p in ps:
        if p["kind"] == "table":
            tables.setdefault((p["company"], p["period_end"]), []).append(p)
    golden = []
    for f in sorted(cache.glob("companyfacts_*.json")):
        cik = int(f.stem.split("_")[1]); meta = by_cik.get(cik)
        if not meta: continue
        t = meta["ticker"]; name = " ".join(w.capitalize() for w in _alias(meta["title"]).split())
        facts = json.load(open(f)).get("facts", {}).get("us-gaap", {})
        done = 0
        for ci, (tags, phrase, rx) in enumerate(CONCEPTS):
            if done >= per_company: break
            for tag in tags:
                rows = [r for r in facts.get(tag, {}).get("units", {}).get("USD", []) if r.get("form") == "10-K" and r.get("fp") == "FY"
                        and r.get("start") and 300 < (__import__("datetime").date.fromisoformat(r["end"]) - __import__("datetime").date.fromisoformat(r["start"])).days < 380]
                rows = [r for r in rows if r["end"][:4] in ("2023", "2024", "2025")]
                for r in sorted(rows, key=lambda r: r["end"], reverse=True):
                    cands = tables.get((t, r["end"]), [])
                    nums = fmt(r["val"])
                    gold = [p["passage_id"] for p in cands
                            if any(re.search(rx, ln, re.I) and any(re.search(rf"(?<![\d,]){re.escape(n)}(?![\d,])", ln) for n in nums)
                                   for ln in p["text"].splitlines())]
                    if 1 <= len(gold) <= 6:
                        yr = cands[0]["year"]
                        golden.append({"qid": f"g{len(golden)+1:03d}", "query": f"What was {name}'s {phrase} in fiscal {yr}?",
                                       "company": t, "year": yr, "concept": tag, "value": r["val"], "gold": gold})
                        done += 1
                        break
                else:
                    continue
                break
    Path(out).write_text("\n".join(json.dumps(g) for g in golden) + "\n")
    print(f"wrote {len(golden)} labelled queries from {len({g['company'] for g in golden})} companies -> {out}")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4])
