"""FastAPI service. Starts a note run, streams graph events (SSE), and resumes interrupts (plan edit / approval)."""
import json
import sqlite3
import uuid

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from prometheus_client import Counter, Gauge, Histogram, make_asgi_app
from pydantic import BaseModel

from analyst_desk import config
from analyst_desk.api import facts, modes
from analyst_desk.graph.build import build_graph
from analyst_desk.graph.verify import verify_numbers

app = FastAPI(title="Analyst Desk")
app.mount("/metrics", make_asgi_app())
RUNS = Counter("analyst_desk_runs_total", "Note runs started")
NOTES = Counter("analyst_desk_notes_total", "Finished runs by outcome", ["status"])
NUMBERS = Counter("analyst_desk_numbers_total", "Numbers in drafted notes", ["verified"])      # verified share = verified / all; Grafana alerts below 98%
VERIFIED_SHARE = Gauge("analyst_desk_verified_share", "Verified share of numbers in the most recent note")
TOKENS = Histogram("analyst_desk_tokens_per_note", "Tokens used per run", buckets=(5e3, 1e4, 2e4, 4e4, 8e4, 1.6e5, 3.2e5))

_cfg = config.load()
_db = config.ROOT / _cfg["checkpoint_db"]
_db.parent.mkdir(parents=True, exist_ok=True)
_saver = SqliteSaver(sqlite3.connect(_db, check_same_thread=False))                  # persistent: survives restarts


_state = {"mode": "offline", "model": None}                      # what the page is currently using
_key: dict = {}                                                  # a key pasted in the page: kept in this process only, never written to disk


def _make_graph(mode: str | None = None, model: str | None = None):
    """Real agents when a model is available; deterministic stubs otherwise (CI, offline demos).
    mode: None = decide like before (key in the environment -> paid, otherwise offline) | offline | paid | free | local."""
    import os
    from analyst_desk.memory import MemoryStore
    from analyst_desk.mcp_servers import filings_kb_server as kb
    if mode is None:
        mode = "offline" if (os.getenv("ANALYST_DESK_STUBS") == "1" or not os.getenv("OPENROUTER_API_KEY")) else "paid"   # STUBS=1 forces the offline graph (tests, CI)
    _state.update(mode=mode, model=model if mode in ("free", "local") else None)
    if mode == "offline":
        return build_graph(_saver), None, MemoryStore()
    from analyst_desk.agents.team import Team
    from analyst_desk.llm import LLM
    budget = _cfg["budget"]["tokens_per_note"] * 20                                     # per-process ceiling; per-note budget is enforced by the graph
    if mode == "paid":
        llm = LLM(budget_tokens=budget)
    else:
        roles = {r: model for r in _cfg["models"]}                                      # one model plays every role (agents, critic, guard)
        llm = (LLM(budget_tokens=budget, models=roles, api_key=os.environ.get("OPENROUTER_API_KEY"), json_mode=False) if mode == "free"
               else LLM(budget_tokens=budget, models=roles, base_url=modes.OLLAMA + "/v1", api_key="ollama", json_mode=False))
    kb.DENSE = mode == "paid"                                                           # query embeddings are a paid call
    team = Team(llm, kb.search, kb.get_passage)
    mem = MemoryStore()
    team.guard_llm = mode == "paid"                                                     # llama-guard is a paid model; free/local use the rule-based guard only
    return build_graph(_saver, team=team, memory=mem, token_budget=_cfg["budget"]["tokens_per_note"]), llm, mem


graph, _llm, memory = _make_graph()


def _warm_index() -> None:
    """Build the search index once at start-up (about a minute) instead of during the first request, where it
    competes with the calculate step for CPU and made that step time out on a slow laptop."""
    try:
        from analyst_desk.mcp_servers import filings_kb_server as kb
        kb._retriever()
    except Exception:
        pass                                                     # no index yet: the first search reports it, as before


if _llm is not None:                                             # live mode only: offline mode never searches
    import threading
    threading.Thread(target=_warm_index, daemon=True).start()


class StartReq(BaseModel):
    request: str
    companies: list[str] = []
    analyst: str = "default"          # selects memory: style prefs, coverage, private watchlist


class ResumeReq(BaseModel):
    value: dict   # {"action": "keep"|"edit", "plan": ...} or {"decision": "approve"|"edit"|"reject", "hash": ..., "note": ...}


def _stream(inp, thread_id: str):
    cfg = {"configurable": {"thread_id": thread_id}}
    yield f"data: {json.dumps({'thread_id': thread_id})}\n\n"
    for chunk in graph.stream(inp, cfg, stream_mode="updates"):
        if "__interrupt__" in chunk:                             # send the pause as data the web page can read (plan to edit / note to approve)
            chunk = {"__interrupt__": [getattr(i, "value", str(i)) for i in chunk["__interrupt__"]]}
        yield f"data: {json.dumps(chunk, default=str)}\n\n"
    _record(cfg)


def _record(cfg) -> None:
    """After a run (or pause at an interrupt): update the metrics the Grafana alert reads. Only counts a draft once."""
    snap = graph.get_state(cfg)
    v = snap.values or {}
    d = v.get("draft")
    if snap.next or not d:                                       # paused for a human, or blocked before drafting
        if not snap.next: NOTES.labels(v.get("status", "unknown")).inc()
        return
    bad = verify_numbers(d, v.get("facts", {}))
    n = len(d.get("numbers", []))
    if n:
        NUMBERS.labels("true").inc(n - len(bad)); NUMBERS.labels("false").inc(len(bad))
        VERIFIED_SHARE.set((n - len(bad)) / n)
    NOTES.labels(v.get("status", "unknown")).inc()
    if _llm is not None: TOKENS.observe(_llm.tokens)


@app.post("/notes")
def start(req: StartReq):
    RUNS.inc()
    tid = str(uuid.uuid4())
    state = {"request": req.request, "analyst": req.analyst}
    if req.companies:                                          # explicit companies skip planner guesswork
        state["plan"] = {"companies": req.companies, "sub_questions": [], "outline": []}
    return StreamingResponse(_stream(state, tid), media_type="text/event-stream")


@app.post("/notes/{thread_id}/resume")
def resume(thread_id: str, req: ResumeReq):
    return StreamingResponse(_stream(Command(resume=req.value), thread_id), media_type="text/event-stream")


@app.get("/healthz")
def health():
    return {"ok": True, "mode": _state["mode"], "live": _llm is not None, "model": _state["model"]}


@app.get("/notes/{thread_id}")
def note_state(thread_id: str):
    snap = graph.get_state({"configurable": {"thread_id": thread_id}})
    v = snap.values or {}
    return {"status": v.get("status"), "waiting_for": list(snap.next), "draft": v.get("draft"), "critic_issues": v.get("critic_issues", [])}


@app.get("/memory/{analyst}")
def memory_export(analyst: str):
    """What the system stores about this analyst (prefs, coverage, private watchlist). Nothing else is kept."""
    return memory.export(analyst)


@app.delete("/memory/{analyst}")
def memory_forget(analyst: str):
    return memory.forget(analyst)


WEB = Path(__file__).with_name("web")


@app.get("/")
def home():
    """The web page (frontend). Everything on it calls the endpoints in this file."""
    return FileResponse(WEB / "index.html")


@app.get("/companies")
def companies():
    return {"covered": facts.covered()}


@app.get("/facts/{ticker}")
def company_facts(ticker: str):
    """Annual revenue / operating income / net income from the cached SEC facts (no model, no key needed)."""
    s = facts.series(ticker)
    if s is None:
        raise HTTPException(404, f"{ticker.upper()} is not one of the covered companies (or its SEC facts are not cached)")
    return s


_explain_cache: dict[str, dict] = {}


@app.get("/explain/{ticker}")
def explain(ticker: str):
    """A short plain-English reading of the growth numbers. With a working key a model writes it using only placeholders;
    code fills every number and rejects any text that contains a digit of its own. Otherwise (or on any error) a fixed template is used."""
    s = facts.series(ticker)
    if s is None:
        raise HTTPException(404, f"{ticker.upper()} is not one of the covered companies")
    key = ticker.upper()
    if key in _explain_cache:
        return _explain_cache[key]
    v = facts.values(s)
    out = {"text": facts.fill(facts.template(v), v), "source": "template"}
    if _llm is not None:
        try:
            names = ", ".join("{" + k + "}" for k in v)
            reply = _llm.chat("specialist",
                              "You write a 3-sentence plain-English reading of a company's growth for a non-expert. "
                              "Write every number ONLY as one of the placeholders in curly braces, exactly as given. "
                              "Never write any digit yourself. Do not give causes, forecasts or advice. "
                              "Meanings: *_mult is a multiple that already ends in x (never add the word 'times'); *_cagr is a yearly growth rate; "
                              "worst_pct is the biggest one-year drop in REVENUE (not margin) and happened in FY{worst_year}; margin_* compare first and last year. "
                              "Use only these placeholders: " + names,
                              "Write the reading now. Facts available: " + ", ".join(f"{{{k}}}={val}" for k, val in v.items()))
            text = facts.fill(reply.strip(), v)
            if text:
                out = {"text": text, "source": "model"}
        except Exception:
            pass                                                 # budget, network or key problems: keep the template
    out["values"] = v
    _explain_cache[key] = out
    return out


class KeyReq(BaseModel):
    api_key: str


class ModeReq(BaseModel):
    mode: str                     # offline | paid | free | local
    model: str | None = None      # for free / local


@app.get("/llm/status")
def llm_status():
    """Everything the page needs to offer the right choice: key + credit, free models, local models, current mode."""
    import os
    key = os.getenv("OPENROUTER_API_KEY")
    ks = modes.key_status(key)
    free = modes.free_models()
    local = modes.local_models()
    if not ks["connected"]:
        advice = "no_key" if not key else "key_problem"
    elif ks["has_credit"] is False:
        advice = "no_credit"
    else:
        advice = "ok"
    return {"current": dict(_state), "key": ks, "advice": advice, "free_models": free, "local": local}


@app.post("/llm/key")
def llm_key(req: KeyReq):
    """Connect a key for this session only (kept in memory, not saved). Returns the same check as /llm/status."""
    import os
    k = req.api_key.strip()
    if not k:
        raise HTTPException(400, "empty key")
    os.environ["OPENROUTER_API_KEY"] = k
    return modes.key_status(k)


@app.post("/llm/mode")
def llm_mode(req: ModeReq):
    """Switch the model the app uses. Do not switch in the middle of a run."""
    import os
    global graph, _llm, memory
    if req.mode not in ("offline", "paid", "free", "local"):
        raise HTTPException(400, "mode must be offline, paid, free or local")
    if req.mode in ("paid", "free") and not os.getenv("OPENROUTER_API_KEY"):
        raise HTTPException(400, "connect an OpenRouter key first")
    if req.mode in ("free", "local") and not req.model:
        raise HTTPException(400, "pick a model")
    if req.mode == "local" and not modes.local_models()["reachable"]:
        raise HTTPException(400, "Ollama is not running on this computer (http://localhost:11434)")
    graph, _llm, memory = _make_graph(req.mode, req.model)
    _explain_cache.clear()
    if _llm is not None and req.mode == "paid":
        import threading
        threading.Thread(target=_warm_index, daemon=True).start()
    return {"ok": True, "current": dict(_state)}
