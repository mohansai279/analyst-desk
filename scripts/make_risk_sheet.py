r"""Build a sheet for hand-labelling risk changes (Item 1A, newest year vs the year before).

Reads data/passages.jsonl (made by ingest_data.bat). For each ticker it takes the Item 1A text of the
newest fiscal year and the one before, splits both into sentences, and lists the newer-year sentences that
have no close match in the older year (word overlap below --thresh). These are CANDIDATES only.
A person reads each one and writes new / not_new in YOUR_LABEL.

Output: evals/risk_labels/risk_sheet.csv (item, company, year_new, year_old, passage_id, sentence,
best_overlap, YOUR_LABEL). Nothing is scored here; the scoring script comes after the labels exist.

Usage:  python scripts\make_risk_sheet.py ADBE AMZN GOOGL MA NVDA QCOM MSFT GS MS CB
"""
import argparse, csv, json, re, sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORD = re.compile(r"[a-z0-9]+")
STOP = set("the a an of and or to in for on by with as is are be may could our we us that this which from at it its their".split())


def words(s: str) -> set[str]:
    return {w for w in WORD.findall(s.lower()) if w not in STOP and len(w) > 2}


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z])", text)
    return [p.strip() for p in parts if len(p.strip()) >= 60]


def overlap(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a) if a else 1.0   # share of the new sentence's words found in the old one


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("tickers", nargs="+")
    ap.add_argument("--passages", default=str(ROOT / "data" / "passages.jsonl"))
    ap.add_argument("--thresh", type=float, default=0.6, help="list sentences whose best overlap is below this")
    ap.add_argument("--max", type=int, default=15, help="max candidates per company")
    ap.add_argument("--out", default=str(ROOT / "evals" / "risk_labels" / "risk_sheet.csv"))
    a = ap.parse_args()

    want = {t.upper() for t in a.tickers}
    by = defaultdict(lambda: defaultdict(list))   # ticker -> year -> [(passage_id, text)]
    with open(a.passages, encoding="utf-8") as f:
        for line in f:
            p = json.loads(line)
            if p["company"] in want and p["item"] == "1A":
                by[p["company"]][p["year"]].append((p["passage_id"], p["text"]))

    rows = []
    for t in sorted(want):
        years = sorted(by[t])
        if len(years) < 2:
            print(f"{t}: need two years of Item 1A, found {years}", file=sys.stderr)
            continue
        new_y, old_y = years[-1], years[-2]
        old_sents = [words(s) for _, tx in by[t][old_y] for s in sentences(tx)]
        cands = []
        for pid, tx in by[t][new_y]:
            for s in sentences(tx):
                w = words(s)
                if len(w) < 6:
                    continue
                best = max((overlap(w, o) for o in old_sents), default=0.0)
                if best < a.thresh:
                    cands.append((best, pid, s))
        cands.sort(key=lambda c: c[0])
        for best, pid, s in cands[: a.max]:
            rows.append({"company": t, "year_new": new_y, "year_old": old_y, "passage_id": pid,
                         "sentence": s, "best_overlap": f"{best:.2f}", "YOUR_LABEL (new / not_new)": ""})
        print(f"{t}: {new_y} vs {old_y}: {min(len(cands), a.max)} candidates (of {len(cands)})")

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        cols = ["item", "company", "year_new", "year_old", "passage_id", "sentence", "best_overlap", "YOUR_LABEL (new / not_new)"]
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for i, r in enumerate(rows, 1):
            w.writerow({"item": i, **r})
    print(f"wrote {len(rows)} rows to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
