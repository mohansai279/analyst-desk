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

## Diagram and numbered walkthrough

![Analyst Desk architecture](img/architecture.png)

(Source: `scripts/make_diagram.py` writes `docs/img/architecture.svg`.) One request: *"Compare Microsoft's and Alphabet's operating margins over the last three fiscal years, and tell me what changed in their risk factors."*

1. **UI and input guard.** The analyst types the request in the web UI. FastAPI streams events back. The input guard checks scope and treats any retrieved or web text as data, never as instructions.
2. **Research lead and planner.** The planner writes sub-questions and an outline and sets the token budget. The analyst can edit the plan at an interrupt. State is saved by the SQLite checkpointer, so a stopped run resumes.
3. **Researchers (parallel).** One per company. They search the filings with hybrid retrieval (BM25 plus vectors, fused with RRF, then a reranker) and return findings with passage IDs.
4. **Quant.** Pulls operating income and revenue as XBRL facts through the edgar server and computes margins in the no-network sandbox. Every number carries a fact ID (concept, period, filing).
5. **Risk-diff.** Compares Item 1A of this year with last year and cites passages for risks added, removed or changed. Known limit: see `docs/RISK_LABELS.md`.
6. **Writer and critic.** The writer never types a number; it writes placeholders that code fills from the facts. `verify_numbers` checks each one. The critic judges whether claims are supported by their passages, at most 2 revision rounds.
7. **Approval gate.** The analyst signs the exact note. The approval is bound to a SHA-256 hash of the note; any edit voids it. Only then does the publisher call the one write tool, `publish_note` on the research-portal server.
8. **Memory.** Stores whitelisted preferences, a private watchlist and past notes ("what changed?"). Policy in `docs/MEMORY_POLICY.md`; export and delete via `/memory/{analyst}`.

Hooks sit between every agent and every tool (permission, token budget, trace, EDGAR rate limit). The traces and metrics feed Prometheus and Grafana; the eval harness, Reflexion and CI run alongside.
