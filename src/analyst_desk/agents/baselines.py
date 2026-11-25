"""Experiment baselines (E1). Same model, same tools, same budget as the team.
 C0: fixed workflow, no agent decisions: code picks companies/metric, quant computes, ONE writer call.
 C1: one agent with all the tools, deciding its own steps in a loop, no parallel fan-out and no critic loop."""
from __future__ import annotations

import re

from analyst_desk import config
from analyst_desk.agents.team import CITE, Team, fmt_value, render
from analyst_desk.llm import BudgetExceeded, LLM


def request_params(req: str) -> tuple[str, int]:
    metric = "net_margin" if re.search(r"net (profit |income )?margin|profit margin", req, re.I) else "operating_margin"
    m = re.search(r"(?:last|past|prior)\s+(\w+)\s+(?:fiscal\s+)?years?", req, re.I)
    words = {"two": 2, "three": 3, "four": 4, "five": 5}
    return metric, words.get(m.group(1).lower(), 3) if m else 3


def _quant(tickers: list[str], metric: str, years: int) -> dict:
    from analyst_desk.agents.quant import compare_companies
    from analyst_desk.mcp_servers.edgar_client import EdgarClient
    client = EdgarClient()
    ciks, missing = client.resolve(tickers)
    if missing:
        raise LookupError(f"unknown tickers: {missing}")
    return compare_companies(client, ciks, years=years, metric=metric)


def run_c0(request: str, llm: LLM, team: Team, analyzer) -> dict:
    tickers = analyzer.analyze(request).companies
    metric, years = request_params(request)
    state = {"request": request, "plan": {"companies": tickers, "sub_questions": [], "outline": ["Summary", "Margins"]},
             "findings": [], "risk_diff": [], "revisions": 0}
    try:
        res = _quant(tickers, metric, years) if tickers else None
    except Exception as e:
        return {"draft": {"text": "", "numbers": [], "passage_ids": []}, "facts": {}, "critic_issues": [f"quant failed: {e}"], "status": "error", "tokens": llm.tokens}
    if not res:
        return {"draft": {"text": "", "numbers": [], "passage_ids": []}, "facts": {}, "critic_issues": ["no covered company"], "status": "drafting", "tokens": llm.tokens}
    # Same tools as the team, but fixed order chosen by code: one search pass per company, risk diff, then ONE writer call.
    # No planner, no parallel fan-out, no critic loop.
    state["plan"]["sub_questions"] = [request]
    for c in tickers[:4]:
        state["findings"] += team.researcher({"company": c, "sub_questions": [request]})["findings"]
    state["risk_diff"] = team.risk_diff(state)["risk_diff"] if re.search(r"\brisk", request, re.I) else []
    state["facts"] = res["facts"]
    state["draft"] = {"text": res["alignment_note"] or "", "numbers": res["numbers"], "passage_ids": []}
    out = team.writer(state)
    return {"draft": out["draft"], "facts": res["facts"], "critic_issues": [], "status": "drafting", "tokens": llm.tokens}


SYSTEM = ("You are a research agent writing a short note on company margins from SEC filings. Each turn reply with ONE JSON action:\n"
          '{"action":"margin","tickers":["MSFT"],"metric":"operating_margin|net_margin","years":3}  -> computes margins by code, returns placeholders {n1}..\n'
          '{"action":"search","query":"...","company":"MSFT","item":"1A"}  -> returns passages\n'
          '{"action":"finish","text":"..."}  -> final note. Use ONLY placeholders like {n1} for numbers (never type digits except years), '
          "name company and fiscal year beside each, no investment advice. Write years as digits.\n"
          "Cite a passage as [PASSAGE_ID] (exactly as returned by search) after every claim taken from search results. "
          "For questions about risk changes, search with item 1A for the company. If a company is not covered, say so and finish without numbers.\n"
          "Covered tickers (the ONLY companies in the filings index): {covered}")


def run_c1(request: str, llm: LLM, search_fn, max_steps: int = 8) -> dict:
    facts: dict = {}
    numbers: list[dict] = []
    seen_ids: set = set()
    scratch = f"Request: {request}"
    note = ""
    covered = ", ".join(t for g in config.load()["companies"].values() for t in g)       # same list the team's planner is given
    for step in range(max_steps):
        try:
            prompt = scratch + ("\n[last step: you must reply with the finish action now]" if step == max_steps - 1 else "")
            a = llm.json("supervisor", SYSTEM.replace("{covered}", covered), prompt)
        except BudgetExceeded:
            break
        act = a.get("action")
        if act == "margin":
            try:
                res = _quant([t.upper() for t in a.get("tickers", [])][:4], a.get("metric", "operating_margin"), int(a.get("years", 3)))
                base = len(numbers)
                facts.update(res["facts"]); numbers += res["numbers"]
                legend = "\n".join(f"{{n{base + i}}} = {re.sub(r' *\\(period end [^)]*\\)', '', n['label'])}" for i, n in enumerate(res["numbers"], 1))
                scratch += f"\n[margin result]\n{legend}\n{res['alignment_note'] or ''}"
            except Exception as e:
                scratch += f"\n[margin error] {type(e).__name__}: {e}"
        elif act == "search":
            r = search_fn(query=str(a.get("query", "")), company=a.get("company"), item=a.get("item"), k=4)
            seen_ids |= {h["passage_id"] for h in r.get("hits", [])}
            scratch += "\n[search result]\n" + "\n".join(f"[{h['passage_id']}] {h['text'][:300]}" for h in r.get("hits", []))
        elif act == "finish":
            note = str(a.get("text", ""))
            break
        else:
            scratch += "\n[error] unknown action"
    used = [n for i, n in enumerate(numbers, 1) if f"{{n{i}}}" in note]
    rendered = render(note, numbers)
    cited = [p for p in dict.fromkeys(CITE.findall(rendered))]
    return {"draft": {"text": rendered, "numbers": used, "passage_ids": cited}, "facts": facts, "critic_issues": [],
            "status": "drafting", "tokens": llm.tokens}
