"""Live end-to-end run on real data + real models (needs .env key, passages.jsonl, edgar cache).
   python scripts/run_note.py "Compare MSFT and GOOGL operating margins and new risk factors" [--embed]
Auto-keeps the plan, prints the note + critic issues at the approval gate, and does NOT publish."""
import json, sys, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from analyst_desk import config  # noqa: F401
from analyst_desk.agents.team import Team
from analyst_desk.graph.build import build_graph
from analyst_desk.llm import LLM
from analyst_desk.mcp_servers import filings_kb_server as kb

req = next(a for a in sys.argv[1:] if not a.startswith("--"))
llm = LLM(verbose=True)
team = Team(llm, kb.search, kb.get_passage)
team.guard_llm = True          # model-based input guard (Llama Guard class) on top of the rules
g = build_graph(MemorySaver(), publish_fn=lambda *a: {"ok": False}, team=team)
cfg = {"configurable": {"thread_id": str(uuid.uuid4())}}
r = g.invoke({"request": req}, cfg)
print("PLAN:", json.dumps(r["__interrupt__"][0].value["plan"], indent=1))
r = g.invoke(Command(resume={"action": "keep"}), cfg)
p = r["__interrupt__"][0].value
print("\n=== NOTE ===\n" + p["note"]["text"])
print("\nnumbers:", [(n["label"], n["value"]) for n in p["note"]["numbers"]])
print("critic issues:", p["critic_issues"] or "none")
print(f"\nllm calls={llm.calls} tokens={llm.tokens} revisions={g.get_state(cfg).values.get('revisions')}")
