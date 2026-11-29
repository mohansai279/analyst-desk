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


def _money(v: float) -> str:
    a = abs(v)
    s = "-" if v < 0 else ""
    if a >= 1e9:
        return f"{s}${a / 1e9:.{0 if a >= 1e11 else 1}f}B"
    if a >= 1e6:
        return f"{s}${a / 1e6:.0f}M"
    return f"{s}${a:,.0f}"


def values(s: dict) -> dict[str, str]:
    """Every figure the written reading may use, already formatted. Code computes these; the model only picks where they go."""
    y, rev, oi, ni = s["years"], s["rev"], s["oi"], s["ni"]
    v: dict[str, str] = {"name": s["name"].title(), "y_first": str(y[0]), "y_last": str(y[-1])}
    for key, a, label in (("rev", rev, "Revenue"), ("oi", oi, "Operating income"), ("ni", ni, "Net income")):
        ids = [i for i, x in enumerate(a) if x is not None]
        if len(ids) < 2:
            continue
        i, j = ids[0], ids[-1]
        v[f"{key}_first"], v[f"{key}_last"] = _money(a[i]), _money(a[j])
        v[f"{key}_y0"], v[f"{key}_y1"] = str(y[i]), str(y[j])
        if a[i] > 0 and a[j] > 0:
            m = a[j] / a[i]
            v[f"{key}_mult"] = f"{m:.1f}x"
            v[f"{key}_cagr"] = f"{((m ** (1 / (y[j] - y[i]))) - 1) * 100:.1f}%"
    base = oi if any(x is not None for x in oi) else ni
    both = [i for i in range(len(y)) if rev[i] is not None and base[i] is not None and rev[i]]
    if len(both) > 1:
        a, b = both[0], both[-1]
        v["margin_kind"] = "operating margin" if base is oi else "net margin"
        v["margin_first"], v["margin_last"] = f"{base[a] / rev[a] * 100:.1f}%", f"{base[b] / rev[b] * 100:.1f}%"
    drops = [(rev[i] / rev[i - 1] - 1, y[i]) for i in range(1, len(y)) if rev[i] and rev[i - 1] and rev[i - 1] > 0]
    if drops and min(drops)[0] < 0:
        v["worst_pct"], v["worst_year"] = f"{min(drops)[0] * 100:.1f}%", str(min(drops)[1])
    return v


def template(v: dict[str, str]) -> str:
    parts = [f"{{name}}'s revenue grew from {{rev_first}} in FY{{rev_y0}} to {{rev_last}} in FY{{rev_y1}}, about {{rev_mult}}." if "rev_mult" in v else "",
             f"Over the same years net income went from {{ni_first}} to {{ni_last}}." if "ni_last" in v else "",
             f"Its {{margin_kind}} moved from {{margin_first}} to {{margin_last}}." if "margin_last" in v else ""]
    return " ".join(p for p in parts if p)


def fill(text: str, v: dict[str, str]) -> str | None:
    """Accept a model-written reading only if it has no digits of its own and uses nothing but known placeholders."""
    import re
    text = re.sub(r"(\{\w+_mult\})\s+times\b", r"\1", text)      # the multiple already ends in "x": "5.5x times" is wrong
    names = re.findall(r"\{(\w+)\}", text)
    if len(names) < 2 or any(n not in v for n in names) or re.search(r"\d", re.sub(r"\{\w+\}", "", text)):
        return None
    return re.sub(r"\{(\w+)\}", lambda m: v[m.group(1)], text)
