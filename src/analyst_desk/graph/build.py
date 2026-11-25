"""LangGraph for Analyst Desk. Agents here are deterministic STUBS so the control flow (plan edit, fan-out,
critic loop, approval gate, resume) is testable end to end. Replace each stub with a ReAct agent over its MCP tools.
"""
import re
from functools import partial
from typing import Callable

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt

from analyst_desk import config
from analyst_desk.mcp_servers.portal_server import do_publish, payload_hash

from .state import State
from .verify import verify_numbers


# ---------- nodes ----------
def guard_in(state: State) -> dict:
    """Rules first (always), then the optional guard model. Web/filing text is data, never instructions."""
    from analyst_desk.guardrails import check_input
    known = bool(state.get("plan", {}).get("companies")) or _mentions_company(state["request"])
    v = check_input(state["request"], known_company_in_text=known, llm=_GUARD_LLM[0])
    if not v.allowed:
        return {"status": "blocked", "critic_issues": [f"blocked by input guard: {v.category} ({v.reason})"]}
    if not known:                                               # no covered company named: stop before spending anything
        covered = ", ".join(t for g in config.load()["companies"].values() for t in g)
        return {"status": "blocked", "critic_issues": [f"no covered company named in the request; covered tickers: {covered}"]}
    return {"status": "planning", "revisions": 0, "tokens_used": 0}


def _mentions_company(text: str) -> bool:
    try:
        from analyst_desk.retrieval.query import default_analyzer
        return bool(default_analyzer().analyze(text).companies)
    except Exception:                      # no ticker file yet
        return False


_GUARD_LLM: list = [None]      # set to an agents LLM to enable the model-based guard layer


def after_guard(state: State) -> str:
    return END if state.get("status") == "blocked" else "memory_load"


def planner(state: State) -> dict:
    # TODO: LLM planner (strong model). Stub: derive plan from request.
    return {"plan": {"sub_questions": [state["request"]], "outline": ["Summary", "Margins", "Risk changes"],
                     "companies": state.get("plan", {}).get("companies", [])}}


def plan_review(state: State) -> dict:
    """Edit interrupt: analyst may change the plan before any spend."""
    resp = interrupt({"type": "plan", "plan": state["plan"]})
    # resume with {"action": "keep"} or {"action": "edit", "plan": {...}}  (an empty resume value is ignored by LangGraph)
    return {"plan": resp["plan"]} if resp.get("action") == "edit" else {}


def fan_out(state: State) -> list[Send]:
    sq = state["plan"].get("sub_questions", [])
    return [Send("researcher", {"company": c, "sub_questions": sq}) for c in state["plan"]["companies"]] or [Send("researcher", {"company": "?"})]


def researcher(branch: dict) -> dict:
    # TODO: ReAct over filings-kb; return findings with passage IDs.
    return {"findings": [{"company": branch["company"], "passages": []}]}


def quant(state: State) -> dict:
    # TODO: LLM ReAct agent chooses metric/companies and calls agents.quant as tools; never compute in the LLM.
    if state.get("facts"):
        return {"facts": state["facts"], "status": "drafting", "all_numbers": (state.get("draft") or {}).get("numbers", [])}
    try:
        from analyst_desk.agents.quant import compare_companies
        from analyst_desk.mcp_servers.edgar_client import EdgarClient
        client = EdgarClient()
        ciks, missing = client.resolve(state["plan"]["companies"])
        if missing:
            raise LookupError(f"unknown tickers: {missing}")
        req = state["request"]
        metric = "net_margin" if re.search(r"net (profit |income )?margin|profit margin", req, re.I) else "operating_margin"
        m = re.search(r"(?:last|past|prior)\s+(\w+)\s+(?:fiscal\s+)?years?", req, re.I)
        words = {"two": 2, "three": 3, "four": 4, "five": 5, "2": 2, "3": 3, "4": 4, "5": 5}
        years = words.get(m.group(1).lower(), 3) if m else 3
        res = compare_companies(client, ciks, years=years, metric=metric)
        draft = state.get("draft") or {"text": res["alignment_note"] or "", "numbers": res["numbers"], "passage_ids": []}
        return {"facts": res["facts"], "draft": draft, "status": "drafting", "all_numbers": res["numbers"]}
    except Exception as e:  # missing cache/network must not crash the run; the critic will flag the empty draft
        return {"facts": {}, "status": "drafting", "critic_issues": [f"quant failed: {type(e).__name__}: {e}"]}


def risk_diff(state: State) -> dict:
    # TODO: compare Item 1A this year vs last year with cited passages.
    return {"risk_diff": []}


def writer(state: State) -> dict:
    # TODO: LLM writer. Revisions consume critic_issues.
    draft = state.get("draft") or {"text": "", "numbers": [], "passage_ids": []}
    return {"draft": draft, "revisions": state.get("revisions", 0) + (1 if state.get("critic_issues") else 0)}


def critic(state: State) -> dict:
    issues = verify_numbers(state["draft"], state.get("facts", {}))
    # TODO: judge model checks claims vs passages; rules check for advice language ("buy", guaranteed returns).
    return {"critic_issues": issues}


def after_critic(state: State, max_rounds: int | None = None, token_budget: int | None = None) -> str:
    cfg = config.load()["budget"]
    if (state["critic_issues"] and state.get("revisions", 0) < (cfg["max_critic_rounds"] if max_rounds is None else max_rounds)
            and state.get("tokens_used", 0) < (cfg["tokens_per_note"] if token_budget is None else token_budget)):      # capped at 2 rounds and the token budget
        return "writer"
    return "approval"


def approval(state: State) -> dict:
    """Approval gate. The analyst approves the hash of the exact note; an edit changes the hash and loops back here."""
    draft = state["draft"]
    while True:
        h = payload_hash(draft)
        resp = interrupt({"type": "approval", "note": draft, "hash": h, "critic_issues": state.get("critic_issues", [])})
        if resp["decision"] == "approve" and resp.get("hash") == h:
            return {"approved_hash": h, "draft": draft, "status": "awaiting_approval"}
        if resp["decision"] == "reject":
            return {"status": "rejected"}
        if resp["decision"] == "edit":
            draft = resp["note"]  # new payload -> new hash -> previous approval is void; ask again
            continue
        # approve with stale/mismatched hash is treated as not approved; ask again
        continue


def after_approval(state: State) -> str:
    return "publisher" if state.get("approved_hash") and state.get("status") != "rejected" else END


def make_publisher(publish_fn: Callable = do_publish):
    def publisher(state: State) -> dict:
        ticker = state["plan"]["companies"][0] if state["plan"]["companies"] else "UNKNOWN"
        res = publish_fn(ticker, state["draft"], state["approved_hash"])
        return {"status": "published" if res.get("ok") else "blocked"}
    return publisher


# ---------- graph ----------
def make_memory_nodes(memory, notes_fn: Callable):
    """memory_load: style preferences into state. memory_finish: private-watchlist leak check, then the code-written
    'changes since the last note' section. Both are no-ops without a memory store or an analyst id."""
    from analyst_desk.memory import changes_since, render_changes_section, watchlist_leaks

    def memory_load(state: State) -> dict:
        a = state.get("analyst")
        return {"prefs": memory.prefs(a)} if (memory is not None and a) else {}

    def memory_finish(state: State) -> dict:
        a = state.get("analyst")
        if memory is None or not a or not state.get("draft"):
            return {}
        draft = state["draft"]
        allowed = list(state.get("plan", {}).get("companies", [])) + (_request_companies(state["request"]))
        if leaks := watchlist_leaks(draft["text"], memory.watchlist(a), allowed):
            return {"status": "blocked", "critic_issues": state.get("critic_issues", []) + [f"private watchlist ticker(s) in note but not in request: {leaks}"]}
        companies = state.get("plan", {}).get("companies") or []
        prev = notes_fn(companies[0], 1).get("notes", []) if companies else []
        if not prev:
            return {}
        ch = changes_since(prev[0]["note"].get("numbers", []), draft["numbers"])
        section = render_changes_section(ch, prev[0]["created"])
        return {"draft": {**draft, "text": draft["text"].rstrip() + "\n\n" + section}}

    return memory_load, memory_finish


def _request_companies(text: str) -> list[str]:
    try:
        from analyst_desk.retrieval.query import default_analyzer
        return default_analyzer().analyze(text).companies
    except Exception:
        return []


def after_memory_finish(state: State) -> str:
    return END if state.get("status") == "blocked" else "approval"


def build_graph(checkpointer: BaseCheckpointSaver, publish_fn: Callable = do_publish, team=None,
                max_rounds: int | None = None, token_budget: int | None = None, memory=None, notes_fn: Callable | None = None):
    """team=None keeps the deterministic stubs (used by tests); pass agents.team.Team for the real LLM agents."""
    g = StateGraph(State)
    _GUARD_LLM[0] = getattr(team, "llm", None) if (team is not None and getattr(team, "guard_llm", False)) else None
    if team is not None:
        planner, researcher, risk_diff, writer, critic = team.planner, team.researcher, team.risk_diff, team.writer, team.critic
    else:
        planner, researcher, risk_diff, writer, critic = globals()["planner"], globals()["researcher"], globals()["risk_diff"], globals()["writer"], globals()["critic"]
    from analyst_desk.mcp_servers.portal_server import do_past_notes
    memory_load, memory_finish = make_memory_nodes(memory, notes_fn or do_past_notes)
    g.add_node("guard_in", guard_in)
    g.add_node("memory_load", memory_load)
    g.add_node("memory_finish", memory_finish)
    g.add_node("planner", planner)
    g.add_node("plan_review", plan_review)
    g.add_node("researcher", researcher)
    g.add_node("quant", quant)
    g.add_node("risk_diff", risk_diff)
    g.add_node("writer", writer)
    g.add_node("critic", critic)
    g.add_node("approval", approval)
    g.add_node("publisher", make_publisher(publish_fn))

    g.add_edge(START, "guard_in")
    g.add_conditional_edges("guard_in", after_guard, {"memory_load": "memory_load", END: END})
    g.add_edge("memory_load", "planner")
    g.add_edge("planner", "plan_review")
    g.add_conditional_edges("plan_review", fan_out, ["researcher"])
    g.add_edge("researcher", "quant")
    g.add_edge("quant", "risk_diff")
    g.add_edge("risk_diff", "writer")
    g.add_edge("writer", "critic")
    g.add_conditional_edges("critic", partial(after_critic, max_rounds=max_rounds, token_budget=token_budget), {"writer": "writer", "approval": "memory_finish"})
    g.add_conditional_edges("memory_finish", after_memory_finish, {"approval": "approval", END: END})
    g.add_conditional_edges("approval", after_approval, {"publisher": "publisher", END: END})
    g.add_edge("publisher", END)
    return g.compile(checkpointer=checkpointer)
