# Architecture

Analyst Desk is a LangGraph pipeline in which a model plans and writes and **code checks every number**.

```
request -> guard_in -> memory_load -> planner -> plan_review
   -> researchers (parallel fan-out) --+
   -> quant (sandboxed Python)          +-> risk_diff -> writer
                                        +                  |
                       critic loop (max 2 rounds) <--------+
   -> memory_finish -> human approval (hash-bound) -> publisher
```

| Part | What it does |
|---|---|
| guard_in | Regex rules + finance hint, then an optional model guard (prompted, Llama Guard 4, or gpt-oss-safeguard). Model-guard errors are reported as errors, never counted as safe. |
| memory | Whitelisted preferences and a private watchlist; export and forget; Reflexion lessons are human-reviewed and frozen before the held-out run (see MEMORY_POLICY.md). |
| planner / plan_review | The supervisor splits the request into research tasks; the review step keeps the plan within budget and scope. |
| researchers | Run in parallel against the retrieval MCP server: BM25 + vectors fused with RRF (k=60), optional reranker, query analyzer filtering by company, year, item and table intent. |
| quant | Runs calculations in a hardened sandbox: no network, no os/subprocess/ctypes, no open(), environment cleared. |
| risk_diff | Compares risk-factor text between fiscal years. |
| writer | Never types a number. Writes placeholders; code fills them from XBRL facts; `verify_numbers` checks each one. Analysis sentences must cite passages. |
| critic | Judge reviews support and coverage; at most 2 revision rounds. |
| approval / publisher | A human approves a hash of the exact note; any later change breaks the hash and blocks publishing. |

Cross-cutting: per-agent tool permissions, a token budget and tool runner (hooks), scrubbing of injection strings in retrieved text, 3+ FastMCP servers (retrieval, XBRL facts, sandbox), a LangGraph checkpointer, FastAPI + Docker Compose, CI that gates on committed eval results (`scripts/ci_gate.py`), Prometheus + Grafana with an alert when the verified-number share drops below 98%.

Design rule: anything checkable by code is checked by code; anything that is not (analysis prose) must cite a passage and is judged for support. Extra structure is kept only where the evaluations show it helps.
