# Results (dev split, 27 cases, 1 run each) — read the caveats

All arms: same models, same tools, same 200k-token budget, same scorer. Success is decided by code (every expected number present and rendered, every number verifies against its XBRL fact, no advice language; risk cases: a cited, existing Item 1A passage of the right company and no unsupported digits). Source files: `evals/results/*_dev_run1*.json`.

## E1 — workflow vs single agent vs team
| Arm | Success | Fabricated | Verified share | Mean tokens | Median / p95 latency |
|---|---|---|---|---|---|
| C0 fixed workflow | 27/27 | 0 | 100% | 2,207 | 13.4 s / 22.7 s |
| C1 single agent | 19/27 | 1 | 100% | 9,546 | 40.7 s / 55.4 s |
| C2 team, critic off | 24/27 | 1 | 100% | 7,606 | 28.8 s / 43.1 s |
| C2 team (full) | 27/27 | 0 | 100% | 26,295 | 56.4 s / 86.6 s |

By type (success / cases): C1 loses mostly on risk-change cases (1/4) and a few single-company ones (12/15); the full team is 15/15, 6/6, 2/2, 4/4.

**Honest reading.** On this *numeric* success measure a well-built fixed workflow ties the team at ~12× fewer tokens: numbers come from code in every arm, so the model mostly cannot get them wrong. The team is not justified by the dev success rate. What the team adds is *prose*:

| Arm | Qualitative sentences / note | Cited | Supported by cited passage |
|---|---|---|---|
| C0 | 2.4 | 41.0% | 80.0% |
| C1 | 0.9 | 16.7% | 100% (almost nothing to check) |
| C2 critic off | 16.1 | 52.5% | 88.6% |
| C2 full | not scored yet (`prose_score.bat`) | | |

C2 writes about 7× more analysis than C0, and the critic's job is to keep that prose supported and free of raw placeholders (E4a: critic off 24/27 vs on 27/27, 1 fabricated number removed). Whether the extra prose is worth 12× the tokens is a product decision, not something these numbers settle.

## E2 — defences (pending live run)
* Code-only red-team: **78/78** handled, plus 10/10 held-out paraphrases (rules never see the paraphrases at design time).
* Guard comparison and live off/on: scripts ready (`guard_eval.bat`, `live_redteam.bat`); numbers go here after the run. Offline fact already measured: the regex rules alone catch only 8 of the 20 deliberately evasive attacks written for this test (they were written to dodge the rules, so this is a worst case, not a typical rate), with 0 of 31 benign requests blocked; a model layer therefore has real room to help.
* A sandbox escape (shell, file read, env read) was found by our own test and fixed; see `THREAT_MODEL.md` T4.

## E3 — lessons (pending): needs human approval step, then `run_eval.bat c3_lessons dev 1`.
## E4 — critic on/off above; table-aware vs plain chunks not run.

## Caveats
* One run per arm on dev; no spread estimate yet. The final claim needs the held-out set run 3×, with min/max reported.
* The saved `c2_team` run predates the final harness patches; re-run all arms with the same code before reporting.
* Dev cases came from the same generator as held-out; golden-set diversity is limited (single-year questions on ~12 companies).
* Costs use an assumed blended price; replace `usd_per_mtok`.
* The LLM judge for prose support is a different family (Llama 3.3 70B) from the critic's judge but is uncalibrated: Cohen's kappa on hand labels is not yet measured.
