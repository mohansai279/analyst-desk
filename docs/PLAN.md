# Analyst Desk build plan and status

DONE = built and tested offline. NEEDS RUN = code ready, needs your key/PC (see `docs/STATUS.md`). OPEN = not done.

| Minimum-bar area | Status |
|---|---|
| MCP servers (3+ FastMCP, typed, read/write marked) | DONE: edgar, filings-kb, python-sandbox (hardened), research-portal (only write tool) |
| Orchestration (typed state, conditional edges, loop, checkpointer, resume) | DONE: SQLite checkpointer in API; resume via `thread_id` |
| Human control (interrupt, exact-payload approval) | DONE: hash-bound, edit voids approval (red-team + tests) |
| Hooks (permissions, budget, trace, scrub) | DONE: every agent tool call goes through them |
| Challenge A: numbers verified by code | DONE: writer never types numbers; `verify_numbers` per fact; 0 fabricated in the full team |
| Retrieval (hybrid, RRF, reranker, query technique, recall@5 on 30+ queries) | Code DONE; NEEDS RUN: embeddings + recall@5 before/after (`build_index.bat`) |
| Challenge B: fan-out vs single agent | DONE on dev (E1 in RESULTS.md); held-out x3 NEEDS RUN |
| Memory (short + long term, written policy) | DONE: `docs/MEMORY_POLICY.md`, export/forget endpoints, leak check |
| Improvement (Reflexion, human review, freeze) | Code DONE; NEEDS RUN + a human approval step (E3) |
| Security (threat model, guardrails, 30+ red-team) | DONE: 78 cases + 10 held-out paraphrases; guard comparison and live off/on NEEDS RUN |
| Evaluation (60+ cases, dev/held-out, judge kappa 20+) | 27 dev + 56 held-out DONE; kappa OPEN (needs hand labels) |
| Deployment (compose, Prometheus/Grafana, CI gate, alert <98%) | DONE: alert rule, provisioned dashboard, GitHub Actions (tests, red-team, eval gate) |

## Rules from the brief we kept
No calculation in the LLM; no mixing fiscal/calendar years or thousands/millions; no EDGAR call without cache; outside text is data.
