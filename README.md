# Analyst Desk

Research notes where every number checks out. A team of agents reads 10-K filings, pulls XBRL facts from SEC EDGAR,
calculates ratios in a sandbox, diffs risk factors year over year, and drafts a cited note that a compliance critic
checks. An analyst signs the exact note before it is published.

Capstone brief: Project 5 in `capstone_fullstack_projects.pdf`. Build status: `docs/PLAN.md` and `docs/STATUS.md` (what still needs a person). Results: `docs/RESULTS.md`. Security: `docs/THREAT_MODEL.md`. Memory: `docs/MEMORY_POLICY.md`.

## Quick start
```bash
pip install -e ".[dev]"
pytest                                   # graph, tools, number verification
cp .env.example .env                     # add OPENROUTER_API_KEY
# set edgar.user_agent (with your contact email) in config/config.yaml
docker compose up                        # api :8000, prometheus :9090, grafana :3000
```
API: `POST /notes {"request": "...", "analyst": "ann"}` streams events and pauses at the plan edit and approval interrupts;
`POST /notes/{thread_id}/resume` continues; `GET /notes/{id}` shows state; `GET|DELETE /memory/{analyst}` exports / forgets stored memory.
Without `OPENROUTER_API_KEY` (or with `ANALYST_DESK_STUBS=1`) the API runs the deterministic offline graph.

On Windows use the `.bat` files: `run_note`, `run_eval <config> <split> <repeat>`, `run_redteam`, `guard_eval`, `live_redteam`, `check_models`, `build_index`, `reflect` / `review_lessons`.

### Choosing the model (Offline / Online / Free / Local)

Click the status pill at the top of the page. Four ways to run:

| Mode | Needs | What you get |
|---|---|---|
| Offline | nothing | Growth charts and SEC facts. Research notes are empty skeletons. |
| Online | OpenRouter key with credit | The tested models from `config.yaml`. |
| Free models | OpenRouter key, no credit | OpenRouter `:free` models, picked from a live list. |
| Local | Ollama on this computer | A local model (for example `ollama pull qwen2.5:14b`). No internet, no key. |

The page checks the key and its credit (`GET /llm/status`). If the key has no credit it tells you to use Free or Local. A key pasted in the page lives only in the running server, never on disk.
Free and Local use the rule-based guard and keyword search only, and the report applies to the tested models only. Every number is still filled by code from SEC facts. Do not switch while a run is in progress.

## Layout
| Path | What |
|---|---|
| `src/analyst_desk/mcp_servers/` | FastMCP servers: `edgar` (cached), `filings-kb`, `python-sandbox`, `research-portal` (only write tool) |
| `src/analyst_desk/graph/` | LangGraph: plan, plan-edit interrupt, parallel researchers, quant, risk-diff, writer, critic loop (max 2), approval gate, publisher |
| `src/analyst_desk/graph/verify.py` | Challenge A: code checks every number against its XBRL fact ID |
| `src/analyst_desk/hooks/` | Pre-tool permission and budget, post-tool trace |
| `src/analyst_desk/memory/`, `reflexion/` | Per-analyst memory (whitelisted prefs, private watchlist) and human-reviewed lessons |
| `src/analyst_desk/guardrails/` | Rule-based input guard + optional guard-model modes (prompted, Llama Guard, gpt-oss-safeguard) |
| `evals/`, `scripts/` | Harness (C0/C1/C2/C3 configs), red-team, guard comparison; `infra/` Prometheus alert + Grafana dashboard |
| `config/config.yaml` | Model IDs, budgets, prompt version (single versioned config) |
| `evals/dev`, `evals/heldout` | Golden set. `heldout/` is git-ignored and must stay unreadable by the agent |

## Three rules
1. The model proposes; code and people decide. No arithmetic in the LLM.
2. Outside text is data, never instructions.
3. A person approves the exact payload. Any edit changes its hash and voids the approval.


## Docs
Submission: [EVAL_REPORT](docs/EVAL_REPORT.pdf) | [EXPERIMENT_LOG](docs/EXPERIMENT_LOG.md) | [CONTRIBUTION_LOG](docs/CONTRIBUTION_LOG.md) | [demo recording](docs/demo/README.md) | architecture diagram `docs/img/architecture.png` (numbered walkthrough in ARCHITECTURE)

Start everything with one command: `docker compose up` (copy `.env.example` to `.env` first and add your own model key; no keys are in the repo).

[ARCHITECTURE](docs/ARCHITECTURE.md) | [METHODOLOGY](docs/METHODOLOGY.md) | [RESULTS](docs/RESULTS.md) | [THREAT_MODEL](docs/THREAT_MODEL.md) | [MEMORY_POLICY](docs/MEMORY_POLICY.md) | [STATUS](docs/STATUS.md)
