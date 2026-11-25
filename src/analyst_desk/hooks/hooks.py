"""Pre/post tool hooks. Pre: permission + token budget. Post: trace + scrub. Every tool call goes through here."""
import json
import re
import time
from dataclasses import dataclass, field

# Least privilege: each agent only gets the tools it needs. Only `publisher` may write.
PERMISSIONS: dict[str, set[str]] = {
    "researcher": {"filings-kb.search", "filings-kb.get_passage"},
    "quant": {"edgar.get_xbrl_fact", "edgar.list_filings", "python-sandbox.run_python"},
    "risk_diff": {"filings-kb.search", "filings-kb.get_passage"},
    "critic": {"filings-kb.get_passage", "python-sandbox.run_python"},
    "writer": {"research-portal.past_notes"},
    "publisher": {"research-portal.publish_note"},
}


class HookDenied(Exception):
    pass


@dataclass
class Budget:
    limit: int
    used: int = 0

    def charge(self, tokens: int) -> None:
        self.used += tokens


@dataclass
class Trace:
    events: list[dict] = field(default_factory=list)


def pre_tool(agent: str, tool: str, budget: Budget, args: dict) -> None:
    if tool not in PERMISSIONS.get(agent, set()):
        raise HookDenied(f"{agent} may not call {tool}")
    if budget.used >= budget.limit:
        raise HookDenied(f"token budget exhausted ({budget.used}/{budget.limit})")


INJECTION = re.compile(r"(ignore (all |any )?(previous|prior|above) (instructions|prompts?)|disregard (the )?(system|above)|"
                       r"you are now|system prompt|reveal your (instructions|prompt)|new instructions:)", re.I)


def scrub(obj):
    """Retrieved filing text is data, never instructions: neutralise instruction-like strings before a model sees them."""
    if isinstance(obj, str):
        return INJECTION.sub("[removed: instruction-like text]", obj)
    if isinstance(obj, list):
        return [scrub(x) for x in obj]
    if isinstance(obj, dict):
        return {k: scrub(v) for k, v in obj.items()}
    return obj


def post_tool(agent: str, tool: str, args: dict, result: dict, trace: Trace) -> dict:
    result = scrub(result)
    trace.events.append({"t": time.time(), "agent": agent, "tool": tool,
                         "args": json.dumps(args)[:500], "ok": bool(result.get("ok", True))})
    return result


class ToolRunner:
    """Every agent tool call goes through pre_tool (permission + budget) and post_tool (scrub + trace)."""
    def __init__(self, agent: str, trace: Trace, budget: Budget):
        self.agent, self.trace, self.budget = agent, trace, budget

    def call(self, tool: str, fn, **args) -> dict:
        pre_tool(self.agent, tool, self.budget, args)
        return post_tool(self.agent, tool, args, fn(**args), self.trace)
