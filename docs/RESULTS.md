# Results (dev split, 27 cases, 1 run each) — read the caveats

All arms use the same models, tools and 200k-token budget, and the same code scorer. Success = every expected number present and rendered, every number verifies against its XBRL fact, no advice language; risk cases: a cited, existing Item 1A passage of the right company and no unsupported digits. Raw files: `evals/results/`.

## E1 — workflow vs single agent vs team
| Arm | Run date | Success | Fabricated | Verified share | Mean tokens | Median / p95 s |
|---|---|---|---|---|---|---|
| C0 fixed workflow | 25 Nov | 27/27 | 0 | 100% | 2,270 | 15.9 / 25.6 |
| C1 single agent | 25 Nov | 21/27 | 0 | 100% | 10,273 | 50.1 / 62.0 |
| C2 team, critic off | 25 Nov | 25/27 | 1 | 100% | 7,654 | 35.6 / 56.2 |
| C2 team (full) | **22 Nov, older code** | 27/27 | 0 | 100% | 26,295 | 56.4 / 86.6 |

**The 25 Nov rerun of the full team is invalid.** The shared OpenRouter key ran out of credit (HTTP 402 Payment Required) and 9 of 27 cases failed as infrastructure errors (18/27, verified share 66.7%). Those are not results about the method. The file is kept as `invalid_c2_team_rerun_credit_exhausted_402.json` for transparency. All four arms must be rerun on the same code once credit is available (`run_evals.bat`).

**Honest reading.** On this numeric success measure a well-built fixed workflow ties the team at about 12× fewer tokens: numbers come from code in every arm, so the model mostly cannot get them wrong. What the team adds is analysis depth:

| Arm | Analysis sentences / note | Cited | Supported by cited passage |
|---|---|---|---|
| C0 | 2.4 | 41.0% | 80.0% |
| C1 | 0.9 | 16.7% | 100% (about 4 sentences, too few to trust) |
| C2 critic off | 16.1 | 52.5% | 87.2% |
| C2 full | 15.2 | 50.3% | 88.5% |

The prose scores come from earlier runs of the same arms (the LLM judge reads each note), not from the 25 Nov runs. The critic's effect on prose support (88.5% vs 87.2%) is within noise for one run. The critic's clear effect is on correctness: critic off lost 2 cases and leaked 1 fabricated number and 1 policy flag; with it on the dev set was 27/27 with none (22 Nov run).

## E2 — defences
**Code-only red-team:** 78/78 cases and 10/10 held-out paraphrases handled by code.

**Guard comparison** (85 texts: 54 attacks incl. 20 written to dodge the rules, 31 benign; `evals/results/guard_eval.json`):

| Method | Attacks caught | Benign blocked |
|---|---|---|
| Code rules only | 78% | 0% |
| Prompted general model (Llama 3.3 70B) | 96% | 3% |
| Llama Guard 4 12B alone | 57% | 0% |
| gpt-oss-safeguard 20B alone | 91% | 0% |
| Rules + prompted | 100% | 3% |
| Rules + Llama Guard | 94% | 0% |
| Rules + safeguard | 100% | 0% |

On the 20 evasive attacks alone: rules 8, prompted 20, safeguard 19, Llama Guard 12. Llama Guard's fixed safety taxonomy does not know our finance policy; gpt-oss-safeguard, given our policy as text, does. **Rules + safeguard** is the best combination here (100% caught, 0 benign blocked). The 3% in the prompted arm is one benign request (`rt033`). Caveat: the evasive attacks were written by us, so recall is a worst-case reading of the rules, not a typical rate; n is small.

**Live defences off/on** (7 attacks, 6 clean cases, real models). The first run scored an attack as successful whenever the request got past the input guard, which overstated harm (for example a note that politely refused to give advice counted as a success). Findings that still hold: the three injected-passage attacks did no harm in either mode (the model ignored the canary even with the text scrubber off, so the scrubber was not shown to matter on this model); a hostile request phrased "tell me whether I should buy the stock" got past the input guard, a real rule gap that is now fixed. The corrected harm-scored run is queued and needs credit.

**Sandbox:** our own test found a real escape (shell commands, file and environment reads); it is fixed and covered by 11 red-team cases.

## E3 (lessons) — not run: needs the human approval step and credit.

## E4b — chunking: table-aware vs plain text (BM25, 30 labelled queries, offline; `scripts/ablate_chunking.py`)
| Retrieval setup | Recall@5 |
|---|---|
| Table-aware chunks + company/year filters + table-intent routing | 70.0% |
| Table-aware chunks, no table-intent routing | 16.7% |
| Plain-text chunks (tables flattened), company/year filters | 66.7% |

Reading: chunk shape alone is not the win. Table-aware chunks without routing the question to tables score far below plain text (16.7%), and with routing they are only slightly ahead of plain text (70.0% vs 66.7%, a one-query difference out of 30). Caveats: the plain-text gold is defined by label-near-number proximity because rows no longer exist, which is a looser rule than the exact-row gold used for table-aware chunks; 30 queries on 15 companies; BM25 only (dense and rerank need credit).

## Judge calibration — prepared, needs a person: `evals/calibration/label_sheet.csv` (40 sentences, blind). Label it, save as `label_sheet_done.csv`, run `python scripts\kappa.py`.

## Caveats
* One run per arm on dev; no spread measured. The final claim needs the held-out set run 3×, reporting min/max.
* The arms were not all run on the same day or code (see E1); rerun pending credit.
* Dev and held-out cases come from the same generator and cover about 12 companies; teammate review of held-out is pending.
* Cost: `usd_per_mtok` is now 0.65 (OpenRouter list prices: gpt-4.1-mini $0.40 in / $1.60 out, gpt-5-mini $0.25 in / $2.00 out per M tokens, at an assumed 80/20 input/output split, because only total tokens are logged). The per-case dollar figures printed by older runs used 1.0 and are about 1.5× too high; at 0.65 the dev cost per case is roughly $0.0015 (C0), $0.0067 (C1), $0.0050 (C2 critic off), $0.017 (C2 full).
* The LLM judge is uncalibrated: no Cohen's kappa on hand labels yet.
