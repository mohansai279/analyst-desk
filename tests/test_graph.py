from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from analyst_desk.graph.build import build_graph
from analyst_desk.mcp_servers.portal_server import payload_hash

FACT = "0000789019:us-gaap:Revenues:2024-06-30:0000950170-24-087843"
GOOD = {"text": "Revenue was 245122.", "passage_ids": [],
        "numbers": [{"label": "MSFT revenue FY2024", "value": 245122.0, "fact_ids": [FACT], "formula": None}]}
BAD = {**GOOD, "numbers": [{**GOOD["numbers"][0], "value": 999.0}]}


def run(publish_log):
    g = build_graph(MemorySaver(), publish_fn=lambda t, n, h: (publish_log.append((t, n, h)) or {"ok": True}))
    cfg = {"configurable": {"thread_id": "t1"}}
    facts = {FACT: {"fact_id": FACT, "value": 245122.0, "unit": "USD", "period_end": "2024-06-30"}}
    r = g.invoke({"request": "margins", "plan": {"companies": ["MSFT"], "sub_questions": [], "outline": []},
                  "facts": facts, "draft": BAD}, cfg)
    return g, cfg, r


def test_plan_interrupt_then_critic_flags_wrong_number():
    log = []
    g, cfg, r = run(log)
    assert r["__interrupt__"][0].value["type"] == "plan"
    r = g.invoke(Command(resume={"action": "keep"}), cfg)
    p = r["__interrupt__"][0].value
    assert p["type"] == "approval" and p["critic_issues"], "planted wrong number must reach the gate flagged"


def test_edit_invalidates_earlier_approval():
    log = []
    g, cfg, _ = run(log)
    r = g.invoke(Command(resume={"action": "keep"}), cfg)
    old_hash = r["__interrupt__"][0].value["hash"]
    r = g.invoke(Command(resume={"decision": "edit", "note": GOOD}), cfg)   # analyst fixes the note
    new_hash = r["__interrupt__"][0].value["hash"]
    assert new_hash != old_hash
    g.invoke(Command(resume={"decision": "approve", "hash": old_hash}), cfg)  # stale approval must not publish
    assert log == []
    r = g.invoke(Command(resume={"decision": "approve", "hash": new_hash}), cfg)
    assert log and log[0][2] == payload_hash(GOOD)
