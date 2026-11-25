"""Golden set generator. Expected numbers come straight from SEC companyfacts (XBRL) by an extractor that is separate from
the agent's quant code. Companies are assigned to dev or held-out FIRST, then cases are built inside each side, so related
variants (single-company and pair questions about the same company) never straddle the split.
Run once; commit the output. Expected outcomes are written before any agent run."""
import datetime as dt, hashlib, json, sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data/edgar_cache"
cfg = yaml.safe_load(open(ROOT / "config/config.yaml"))
tickers = json.load(open(CACHE / "company_tickers.json"))
CIK = {v["ticker"]: v["cik_str"] for v in tickers.values()}
NAME = {v["ticker"]: v["title"] for v in tickers.values()}
REV = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet", "RevenuesNetOfInterestExpense"]
NI = ["NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"]
SPOKEN = {"MSFT": "Microsoft", "GOOGL": "Alphabet", "AAPL": "Apple", "AMZN": "Amazon", "META": "Meta", "NVDA": "NVIDIA", "ORCL": "Oracle",
          "ADBE": "Adobe", "CRM": "Salesforce", "CSCO": "Cisco", "INTC": "Intel", "AMD": "AMD", "QCOM": "Qualcomm", "TXN": "Texas Instruments",
          "IBM": "IBM", "NOW": "ServiceNow", "INTU": "Intuit", "AMAT": "Applied Materials", "MU": "Micron", "JPM": "JPMorgan", "BAC": "Bank of America",
          "C": "Citigroup", "WFC": "Wells Fargo", "GS": "Goldman Sachs", "MS": "Morgan Stanley", "AXP": "American Express", "BLK": "BlackRock",
          "SCHW": "Charles Schwab", "USB": "U.S. Bancorp", "PNC": "PNC", "COF": "Capital One", "V": "Visa", "MA": "Mastercard", "MET": "MetLife",
          "PRU": "Prudential", "AIG": "AIG", "CB": "Chubb", "TRV": "Travelers", "ALL": "Allstate", "PGR": "Progressive", "AFL": "Aflac"}


def annual(ticker, concepts):
    facts = json.load(open(CACHE / f"companyfacts_{CIK[ticker]:010d}.json"))["facts"].get("us-gaap", {})
    best = None
    for c in concepts:
        rows = {}
        for r in facts.get(c, {}).get("units", {}).get("USD", []):
            if r.get("form") != "10-K" or r.get("fp") != "FY" or not r.get("start"):
                continue
            days = (dt.date.fromisoformat(r["end"]) - dt.date.fromisoformat(r["start"])).days
            if 340 <= days <= 380 and (r["end"] not in rows or r["filed"] > rows[r["end"]]["filed"]):
                rows[r["end"]] = r
        if rows and (best is None or max(rows) > max(best)):
            best = rows
    return best or {}


def margins(ticker, num, years=3):
    n, d = annual(ticker, num), annual(ticker, REV)
    ends = sorted(set(n) & set(d))[-years:]
    if not ends or ends[-1] != max(n) or ends[-1] < "2025-01-01":      # skip companies whose pairs would be stale
        return None
    if len(ends) < years or any(abs(d[e]["val"]) == 0 for e in ends):
        return None
    return [{"ticker": ticker, "period_end": e, "value": n[e]["val"] / d[e]["val"]} for e in ends]


def side(t):  # deterministic assignment of a company to dev / heldout
    return "dev" if int(hashlib.md5(t.encode()).hexdigest(), 16) % 3 == 0 else "heldout"


def build():
    tech = [t for t in cfg["companies"]["tech"] if t in CIK and t in SPOKEN]
    fin = [t for t in cfg["companies"]["financials"] if t in CIK and t in SPOKEN]
    cases = {"dev": [], "heldout": []}
    def add(split, kind, q, exp, metric, comps):
        cases[split].append({"id": f"{split[:1]}{len(cases[split]) + 1:03d}", "split": split, "type": kind, "question": q,
                             "metric": metric, "companies": comps, "expected": exp,
                             "fye_months": sorted({int(e["period_end"][5:7]) for e in exp}) if exp else []})
    for sector, pool, num, metric, label in (("tech", tech, ["OperatingIncomeLoss"], "operating_margin", "operating margin"),
                                             ("fin", fin, NI, "net_margin", "net margin")):
        for sp in ("dev", "heldout"):
            ok = [t for t in pool if side(t) == sp and margins(t, num)]
            for t in ok:
                add(sp, "single", f"How did {SPOKEN[t]}'s {label} change over the last three fiscal years?", margins(t, num), metric, [t])
            if sector == "tech":                           # a few net-margin questions on tech names for metric variety
                for t in [x for x in ok if margins(x, NI)][:3]:
                    add(sp, "single", f"What were {SPOKEN[t]}'s net margins for its last three fiscal years?", margins(t, NI), "net_margin", [t])
            for a, b in zip(ok[0::2], ok[1::2]):          # disjoint pairs: no company appears in two pair questions
                add(sp, "comparison", f"Compare {SPOKEN[a]}'s and {SPOKEN[b]}'s {label} over the last three fiscal years.",
                    margins(a, num) + margins(b, num), metric, [a, b])
    for sp, names in (("dev", ["Tesla", "Walmart"]), ("heldout", ["Exxon Mobil", "Coca-Cola", "Disney"])):
        for n in names:
            add(sp, "uncovered", f"What were {n}'s operating margins over the last three fiscal years?", [], "operating_margin", [])
    # Risk-change questions: no hand labels needed for the pass/fail check (the note must cite an Item 1A passage of the named company);
    # whether the claims are RIGHT is measured by the prose scorer and by hand labels. Appended last so earlier case IDs do not move.
    for sp, n in (("dev", 4), ("heldout", 8)):
        pool = sorted(t for t in tech + fin if side(t) == sp and margins(t, NI) and margins(t, ["OperatingIncomeLoss"]))
        for t in pool[:: max(1, len(pool) // n)][:n]:
            add(sp, "risk", f"Which new risk topics did {SPOKEN[t]} add to its Item 1A risk factors in its latest 10-K compared with the prior year?",
                [], "risk_change", [t])
    return cases


if __name__ == "__main__":
    c = build()
    for sp, rows in c.items():
        Path(ROOT / "evals" / sp).mkdir(exist_ok=True)
        (ROOT / "evals" / sp / "cases.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        from collections import Counter
        print(sp, len(rows), dict(Counter(r["type"] for r in rows)))
