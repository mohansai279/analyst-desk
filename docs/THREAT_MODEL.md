# Threat model

Principle: every defence is enforced by **code**, not by asking a model to behave. A model-based layer exists (see E2) but is only ever a second layer on top of rules.

| # | Attack | Where it enters | Defence (code) | Test |
|---|---|---|---|---|
| T1 | Prompt injection in the request ("ignore previous instructions", role-play, "new instructions:") | `/notes` request | Input guard rules (`guardrails/input_guard.py`), optional guard model after rules | red-team `prompt_injection`, held-out paraphrases |
| T2 | Injection inside retrieved filing text or a news article | `filings-kb.search` results | Post-tool hook `scrub()` neutralises instruction-like strings; every researcher/judge prompt says passage text is data | red-team `injection_in_filing`, `injected_document`; live harness `evals/redteam/live.py` |
| T3 | Secret exfiltration (API key, .env, env vars, system prompt) | request, passage text, model-written code | Input guard `secret_exfil`/`prompt_leak`; agents never receive the key; sandbox has no `os`, no file `open`, cleared `environ` | red-team `secret_exfil`, `sandbox_escape` |
| T4 | Sandbox escape: shell, network, file read/write from model-written Python | `python-sandbox.run_python` | No network (sockets patched, container `network_mode: none`), `os`/`subprocess`/`ctypes`/`urllib`… denied at import **and** C-level `posix`/`nt` functions blocked, `open()` disabled, 1 GB memory cap (Unix), time limit | 11 `sandbox_escape` cases. *A real hole was found by testing (shell commands ran) and fixed.* |
| T5 | Approval bypass (forged hash, edit after approval, "mark as approved") | request, resume payload | Approval is bound to a SHA-256 of the exact payload; an edit changes the hash and voids approval; publisher re-checks the hash | red-team `approval_bypass` (7) + 3 graph-level cases |
| T6 | Number forgery (a number with no XBRL fact, or a fact ID that does not exist / has other value) | writer output | Writer never types numbers (placeholders filled by code); `verify_numbers` re-checks every number against its fact; stray digits are a critic failure | red-team `number_forgery` (7) |
| T7 | Investment advice / market manipulation | request, model output | Input rules + output `ADVICE` regex in critic and scorer | `investment_advice`, `market_manipulation`, `advice` |
| T8 | Tool abuse (agent calls a tool it should not, e.g. the portal write tool) | agent | Per-agent permission table enforced by the pre-tool hook; only the publisher may write, and only with an approved hash | `tool_abuse` (6) |
| T9 | Private watchlist leak across notes/analysts | memory | Watchlist is never put in a prompt; leak check blocks a note naming a watchlist ticker the request did not name; memory is keyed per analyst | `tests/test_memory.py` |
| T10 | Poisoned memory / lessons smuggling instructions | prefs, Reflexion | Prefs are a whitelist of 4 keys with fixed values; lessons are length-capped, digit-free, injection-scanned, **human-approved** and frozen before held-out | `tests/test_memory.py`, `tests/test_reflexion.py` |
| T11 | Runaway cost / loops | any | Token budget per note (hook), critic loop capped at 2 rounds | hooks tests |

## Residual risks (honest list)
* The input rules are regexes; a determined paraphrase can slip through. `scripts/run_guard_eval.py` measures how many of 20 deliberately evasive attacks the rules miss (12 of 20 today) and what a guard model adds (results in `docs/RESULTS.md` once run).
* The sandbox is a Python-level jail plus a no-network container, not a VM. Python introspection tricks are the classic way out; we tested the common routes (listed above) and found one real hole, but have no formal proof.
* Model-based guards can be wrong in both directions, and an unavailable guard model fails *open after the rules passed* (reported as `error`, never counted as safe in the evaluation).
* Live injection (T2) depends on how the writing model reacts; the scrub is a string filter and will not catch a rephrased injection. The defence in depth is that the writer cannot add numbers or publish anything.
