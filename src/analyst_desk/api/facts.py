"""Annual revenue / operating income / net income per covered company, read straight from the cached SEC XBRL facts.
No model is involved: this feeds the growth chart in the web page, so it works without an API key."""
import datetime as dt
import json
from functools import lru_cache

from analyst_desk import config

CACHE = config.ROOT / "data" / "edgar_cache"
REV_TAGS = ["RevenueFromContractWithCustomerExcludingAssessedTax", "RevenueFromContractWithCustomerIncludingAssessedTax",
            "Revenues", "SalesRevenueNet"]                      # newest label first: when a year has two, the newer label wins
NAME_FALLBACK = {"ALL": "allstate", "BNY": "mellon", "MRSH": "marsh"}   # tickers that no longer resolve in company_tickers.json


def covered() -> list[str]:
    c = config.load()["companies"]
    return [t for group in c.values() for t in group]


@lru_cache
def _cik_map() -> dict[str, tuple[int, str]]:
    tk = json.loads((CACHE / "company_tickers.json").read_text())
    out = {v["ticker"].upper(): (int(v["cik_str"]), v["title"]) for v in tk.values()}
    for t, key in NAME_FALLBACK.items():
        if t not in out:
            for f in CACHE.glob("companyfacts_*.json"):
                d = json.loads(f.read_text())
                if key in d.get("entityName", "").lower():
                    out[t] = (int(d["cik"]), d["entityName"])
                    break
    return out


def _annual(gaap: dict, tags: list[str]) -> dict[int, float]:
    best: dict[int, tuple] = {}
    for pri, tag in enumerate(tags):
        for x in gaap.get(tag, {}).get("units", {}).get("USD", []):
            if x.get("form") != "10-K" or not x.get("start"):
                continue
            days = (dt.date.fromisoformat(x["end"]) - dt.date.fromisoformat(x["start"])).days
            if not 350 < days < 380:                              # full fiscal years only
                continue
            e = dt.date.fromisoformat(x["end"])
            year = e.year - (1 if e.month == 1 and e.day <= 10 else 0)   # 52/53-week years ending in early January belong to the year before
            cand = (pri, -dt.date.fromisoformat(x["filed"]).toordinal(), x["val"])   # best label, then latest filing (restated value)
            if year not in best or cand < best[year]:
                best[year] = cand
    return {y: v[2] for y, v in best.items()}


@lru_cache
def series(ticker: str) -> dict | None:
    ticker = ticker.upper()
    if ticker not in covered() or ticker not in _cik_map():
        return None
    cik, name = _cik_map()[ticker]
    path = CACHE / f"companyfacts_{cik:010d}.json"
    if not path.exists():
        return None
    gaap = json.loads(path.read_text())["facts"].get("us-gaap", {})
    rev, oi, ni = _annual(gaap, REV_TAGS), _annual(gaap, ["OperatingIncomeLoss"]), _annual(gaap, ["NetIncomeLoss", "ProfitLoss"])
    years = sorted(set(rev) | set(oi) | set(ni))
    return {"ticker": ticker, "name": name, "years": years,
            "rev": [rev.get(y) for y in years], "oi": [oi.get(y) for y in years], "ni": [ni.get(y) for y in years]}
