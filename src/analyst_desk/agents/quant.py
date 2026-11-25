"""Quant core (Challenge A). Deterministic: XBRL facts in, ratios out, every number carries fact IDs.

No arithmetic happens in the LLM: ratios are computed by code that runs inside the python-sandbox tool.
The LLM quant agent (TODO) only chooses which company/concept/period to ask for and calls these functions as tools.
"""
from __future__ import annotations

from analyst_desk.mcp_servers import sandbox_server
from analyst_desk.mcp_servers.edgar_client import EdgarClient

# Companies tag revenue differently; try in order. (Banks have no operating income: use net_margin for them.)
REVENUE = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet", "RevenuesNetOfInterestExpense"]   # last = bank net revenue
OPERATING_INCOME = ["OperatingIncomeLoss"]
NET_INCOME = ["NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"]   # first wins unless a later tag has newer data


def fiscal_label(period_end: str) -> int:
    """Fiscal-year label = calendar year of period end; Jan/early-Feb year-ends belong to the prior year (retail rule)."""
    y, m = int(period_end[:4]), int(period_end[5:7])
    return y - 1 if m == 1 else y


def _first_concept(client: EdgarClient, cik: int, concepts: list[str]) -> tuple[str, list[dict]]:
    """Pick the candidate tag with the MOST RECENT annual data (ties: earlier in the list wins).

    Companies switch tags over time (e.g. MSFT used 'Revenues' until 2010, then the contract-revenue tag), so taking the
    first tag that merely exists would silently return decade-old numbers.
    """
    best: tuple[str, list[dict]] | None = None
    for c in concepts:
        rows = client.annual_facts(cik, c)
        if rows and (best is None or rows[-1]["period_end"] > best[1][-1]["period_end"]):
            best = (c, rows)
    if best is None:
        raise LookupError(f"none of {concepts} found for CIK {cik}")
    return best


def ratio_by_year(client: EdgarClient, ticker: str, cik: int, num: list[str], den: list[str],
                  years: int = 3, name: str = "operating margin") -> dict:
    """Return {'facts': {fact_id: Fact}, 'numbers': [NumberClaim...], 'fye_month': int}.

    Periods are matched on the exact period-end date, so a numerator and denominator can never come from different years.
    """
    nc, nrows = _first_concept(client, cik, num)
    dc, drows = _first_concept(client, cik, den)
    dmap = {r["period_end"]: r for r in drows}
    pairs = [(r, dmap[r["period_end"]]) for r in nrows if r["period_end"] in dmap][-years:]
    if not pairs:
        raise LookupError(f"{ticker}: no overlapping annual periods for {nc} and {dc}")
    if pairs[-1][0]["period_end"] != nrows[-1]["period_end"]:      # never return old years just because the other tag stopped being used
        raise LookupError(f"{ticker}: {dc} is stale (latest {drows[-1]['period_end']} vs {nc} {nrows[-1]['period_end']}); refusing to use old years")

    # All division happens in the sandbox.
    code = ("import json\npairs = %r\nprint(json.dumps([n / d for n, d in pairs]))"
            % [(n["value"], d["value"]) for n, d in pairs])
    res = sandbox_server.run_python(code)
    if not res["ok"]:
        raise RuntimeError(f"sandbox failed: {res}")

    facts, numbers = {}, []
    for (n, d), val in zip(pairs, res["result"]):
        for r in (n, d):
            facts[r["fact_id"]] = {"fact_id": r["fact_id"], "value": float(r["value"]),
                                   "unit": r["unit"], "period_end": r["period_end"]}
        numbers.append({
            "label": f"{ticker} {name} FY{n.get('fiscal_year') or fiscal_label(n['period_end'])} (period end {n['period_end']})",
            "value": val, "fact_ids": [n["fact_id"], d["fact_id"]], "formula": f"{nc}/{dc}",
        })
    # also expose the inputs as directly verifiable figures, so the writer can show revenue / income without typing numbers itself
    part = {"OperatingIncomeLoss": "operating income", "NetIncomeLoss": "net income", "ProfitLoss": "net income",
            "NetIncomeLossAvailableToCommonStockholdersBasic": "net income"}
    for (n, d), _ in zip(pairs, res["result"]):
        for r, nm in ((d, "revenue"), (n, part.get(nc, "income"))):
            numbers.append({"label": f"{ticker} {nm} FY{n.get('fiscal_year') or fiscal_label(n['period_end'])} (period end {n['period_end']})",
                            "value": float(r["value"]), "fact_ids": [r["fact_id"]], "formula": None})
    return {"facts": facts, "numbers": numbers, "fye_month": int(pairs[-1][0]["period_end"][5:7])}


def compare_companies(client: EdgarClient, companies: dict[str, int], years: int = 3,
                      metric: str = "operating_margin") -> dict:
    """Like-for-like comparison across companies with possibly different fiscal year-ends."""
    num, den, label = (OPERATING_INCOME, REVENUE, "operating margin") if metric == "operating_margin" \
        else (NET_INCOME, REVENUE, "net margin")
    facts, numbers, fye = {}, [], {}
    for t, cik in companies.items():
        r = ratio_by_year(client, t, cik, num, den, years, label)
        facts.update(r["facts"]); numbers += r["numbers"]; fye[t] = r["fye_month"]
    note = None
    if len(set(fye.values())) > 1:
        note = ("Fiscal year-ends differ (" + ", ".join(f"{t}: month {m}" for t, m in fye.items()) +
                "). Each company is shown on its own fiscal year; do not describe them as the same calendar period.")
    return {"facts": facts, "numbers": numbers, "alignment_note": note}
