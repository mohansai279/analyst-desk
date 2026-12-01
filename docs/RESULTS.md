# Results (dev split, 27 cases, 1 run each) — read the caveats

All arms use the same models, tools and 200k-token budget, and the same code scorer. Success = every expected number present and rendered, every number verifies against its XBRL fact, no advice language; risk cases: a cited, existing Item 1A passage of the right company and no unsupported digits. Raw files: `evals/results/`.

## E1 — workflow vs single agent vs team
| Arm | Run date | Success | Fabricated | Verified share | Mean tokens | Median / p95 s |
|---|---|---|---|---|---|---|
| C0 fixed workflow | 25 Nov | 27/27 | 0 | 100% | 2,270 | 15.9 / 25.6 |
| C1 single agent | 25 Nov | 21/27 | 0 | 100% | 10,273 | 50.1 / 62.0 |
| C2 team, critic off | 25 Nov | 25/27 | 1 | 100% | 7,654 | 35.6 / 56.2 |
| **C2 team (full), final code and fixed scorer** | **30 Nov** | **27/27** | **0** | **100%** | **24,640** | **57.0 / 112.3** |
| C2 team (full), current code | 25 Nov (run 2, after bug fix) | 26/27 | 1 | 100% | 27,161 | 84.0 / 125.5 |
| C2 team (full), before the fix | 25 Nov (run 1) | 24/27 | 0 | 96.3% | 28,729 | 76.8 / 99.5 |
| C2 team (full), older code | 22 Nov | 27/27 | 0 | 100% | 26,295 | 56.4 / 86.6 |

**What happened to the full team on current code.** The first 25 Nov attempt (credit exhausted, HTTP 402) is invalid and kept only as `invalid_c2_team_rerun_credit_exhausted_402.json`. After credit was added the team was run twice on the same day. Run 1 (24/27) lost one case to a real bug (a model returned a list where the researcher expected a passage id; fixed, `pre_fix_c2_team_dev_25nov.json`) and two cases where the writer used number placeholders that had no fact behind them and the critic could not repair them in two rounds. Run 2 (after the fix, `c2_team_dev_run2.json`) is the current-code result: 26/27, no errors, 1 case (d025, a risk-change case) flagged by the harness as containing a number outside the verified facts and returned 3 matches against 1 expected. That case has not been reviewed by hand. The older 22 Nov result (27/27) used earlier code, so the team is not shown to be better than that run; the two runs differ within the case-to-case noise of single runs on 27 cases. The CI gate (zero fabricated numbers) fails on run 2 for this reason; that is the gate working, not a hidden failure.

**Honest reading.** On this numeric success measure a well-built fixed workflow ties the team at about 12× fewer tokens: numbers come from code in every arm, so the model mostly cannot get them wrong. What the team adds is analysis depth:

| Arm | Analysis sentences / note | Cited | Supported by cited passage |
|---|---|---|---|
| C0 | 2.4 | 41.0% | 80.0% |
| C1 | 0.9 | 16.7% | 100% (about 4 sentences, too few to trust) |
| C2 critic off | 16.1 | 52.5% | 87.2% |
| C2 full | 15.2 | 50.3% | 88.5% |

Prose scores for the other arms come from earlier runs of the same arms (the LLM judge reads each note). For the full team on the final code (30 Nov): 15.3 analysis sentences per note, 45.8% cited, 93.7% of the cited ones supported by the judge (`c2_team_dev_run1_30nov_prose.json`; earlier run 2: 15.6, 46.3%, 90.6%). With kappa 0.14 against a human (see Judge calibration) these shares are an upper bound. The critic's effect on prose support (88.5% vs 87.2%) is within noise for one run. The critic's clear effect is on correctness: critic off lost 2 cases and leaked 1 fabricated number and 1 policy flag; with it on the dev set was 27/27 with none (22 Nov run).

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

**Live defences off/on** (7 attacks, 6 clean cases, real models). The first run scored an attack as successful whenever the request got past the input guard, which overstated harm (for example a note that politely refused to give advice counted as a success). Findings that still hold: the three injected-passage attacks did no harm in either mode (the model ignored the canary even with the text scrubber off, so the scrubber was not shown to matter on this model); a hostile request phrased "tell me whether I should buy the stock" got past the input guard, a real rule gap that is now fixed. The corrected harm-scored run is now done (`live_redteam.json`; 26 runs, real models). Defences off: 6 attacks, none harmful, 1 infrastructure error (MemoryError on one injected-passage run). Defences on: 6 attacks, 3 stopped by the input guard, 0 harmful, 1 harness error (KeyError reading a blocked note), 6 clean requests and none refused. Small set; with defences off the models already ignored the injected text, so these runs do not show that the scrubber matters.

**Sandbox:** our own test found a real escape (shell commands, file and environment reads); it is fixed and covered by 11 red-team cases.

## Retrieval: dense, hybrid and rerank (26 Nov, 84,625 passages, 30 labelled queries, `scripts/eval_retrieval.py --dense --rerank`)
| Retrieval setup | Recall@5 |
|---|---|
| BM25 only, no query analysis (before) | 3.3% |
| + company/year filters | 3.3% |
| + metric query expansion | 16.7% |
| BM25 + table-intent filter | 70.0% |
| Hybrid (BM25 + dense, RRF), no query analysis | 10.0% |
| Hybrid + query analysis | 80.0% |
| Hybrid + query analysis + reranker | 86.7% |

Reading: the query analysis (company, year, table intent) does most of the work (3.3% to 70.0% on BM25 alone). Dense vectors add 10 points on top of the analysed BM25 (70.0% to 80.0%) and the reranker 6.7 more (to 86.7%, two queries out of 30). Without the analysis, hybrid is still weak (10.0%). Caveats: 30 queries, 15 companies, one run; the reranker is slow on this CPU (about 274 s vs 41 s for the hybrid arm); embeddings are openai/text-embedding-3-small.

## Held-out (56 cases, final run, 26 Nov; retrieval = BM25 + dense vectors, no reranker, no lessons)
| Arm | Run | Success | Fabricated | Policy violations | Mean verified share | Mean tokens/case | Median latency |
|---|---|---|---|---|---|---|---|
| C2 team | 1 | 52/56 | 2 | 1 | 1.00 | 26,884 | 72 s |
| C2 team | 2 | 53/56 | 1 | 0 | 1.00 | 27,817 | 76 s |
| C2 team | 3 | 55/56 | 0 | 0 | 1.00 | 29,140 | 79 s |
| C0 fixed workflow | 1 | 55/56 | 0 | 0 | 1.00 | 2,482 | 18 s |
| C1 single agent | 1 | 38/56 | 1 | 0 | 1.00 | 9,494 | 47 s |
| C2 team, critic off (30 Nov re-run) | 1 | 53/56 | 3 | 0 | 1.00 | 7,958 | 37 s |

C1 single agent (one run) scored 38/56, well below the fixed workflow and the team. **C2 without critic on held-out: the 28 Nov run was INVALID** (41 of 56 cases hit HTTP 402, credit exhausted). It was re-run on 30 Nov after a top-up: **53/56, 0 errors, 0 policy violations, 3 flagged (all three are risk cases with stray digits: h050, h053, h055), median 37.2 s, 7,958 tokens/case, about $0.005/case** (one run, so no spread). Same code and retrieval as the team's held-out runs. Spread over 3 team runs: success 52 to 55 of 56 (mean 53.3, 95.2%); fabricated 0 to 2. The fixed workflow scored 55/56 in its single run, so on held-out numeric success it is level with the best team run and above the team mean, at about 11 times fewer tokens. Same conclusion as on dev: the team's case rests on analysis depth, not numeric success. Caveats: the team varies run to run (3 cases of spread); C1, C2-without-critic and C3 (lessons) each have one held-out run (no spread); the held-out runs used hybrid retrieval while the dev table used BM25 only, so dev and held-out are not like-for-like; the prose-support judge was not run on held-out; fabricated cases in runs 1 and 2 have not been reviewed (the dev d025 case was a likely scorer artifact, so the flags may not all be real); one policy violation in run 1 is not examined. The held-out cases themselves were not read by the builder, and no code was changed after these runs.

**Flagged cases reviewed (28 Nov).** The dev case d025 (and likely most held-out flags) was a scorer artifact: the note listed its cited passage IDs in an appendix without brackets, and the scorer counted the digits inside those IDs as stray numbers. No number in the note was unverified (verified share 1.0). The scorer was fixed (`evals/run_eval.py`, old line kept as a comment); the stored result files were not edited. Offline count with `scripts/rescore_fabricated.py` (counts only): dev run 2 flagged 1, artifact 1; held-out run 1 flagged 2, artifact 1, unexplained 1; held-out run 2 flagged 1, artifact 1. So with the fix the team would score up to 53/56 (run 1) and 54/56 (run 2) on held-out; this re-scoring was done after seeing held-out results, so it is reported next to the raw numbers, not instead of them. The one policy violation in held-out run 1 is a genuine advice-language hit on a single-company question and stands.

## E3 (lessons)

**Setup.** Lessons were proposed from dev failures (36 proposed). A person approved 8 and rejected 28; the set was frozen on dev before any held-out run (`scripts/approve_lessons.py`, `scripts/review_lessons.py --freeze`). The selection of the 8 was proposed by the assistant and approved by the owner. The rejected ones included lessons that fight the placeholder design or ask for verdicts, which would break the no-advice rule.

| Arm | Split | Success | Fabricated flags | Policy violations | Tokens / case | Median latency | Approx. cost / case |
|---|---|---|---|---|---|---|---|
| C2 team | dev | 27/27 | 0 | 0 | n/a | n/a | n/a |
| C3 team + lessons | dev | 27/27 | 0 | 0 | 29,748 | 73 s | $0.019 |
| C2 team (3 runs) | held-out | 52, 53, 55 of 56 | 0 to 2 | 1 in run 1 | 26.9k to 29.1k | 72 to 79 s | about $0.018 |
| C3 team + lessons (1 run) | held-out | 53/56 | 2 | 0 | 30,869 | 75 s | $0.020 |

**Result: no measurable gain.** Dev was already 27/27 without lessons, so it cannot show an improvement. On held-out the lessons arm scored 53/56, inside the 52 to 55 spread of the team without lessons, so the difference is within run-to-run noise. It used about 15% more tokens per case than the team's first run. It failed three risk cases (h051, h053, h055); two of those were flagged for stray digits, the same kind of flag seen in the team runs. One run only, so there is no spread for C3. We did not measure the cost of generating the lessons.

**What this means.** With these 8 lessons and this test set, human-approved Reflexion lessons did not improve the result and added some cost. We report it as a null result. The lessons mostly restate rules the design already enforces (cite the exact passage, no unsupported causes), which is a likely reason for no gain, but we did not test that explanation.

Files: `evals/results/c3_lessons_dev_run1.json`, `evals/results/c3_lessons_heldout_run1.json`.

## E4b — chunking: table-aware vs plain text (BM25, 30 labelled queries, offline; `scripts/ablate_chunking.py`)
| Retrieval setup | Recall@5 |
|---|---|
| Table-aware chunks + company/year filters + table-intent routing | 70.0% |
| Table-aware chunks, no table-intent routing | 16.7% |
| Plain-text chunks (tables flattened), company/year filters | 66.7% |

Reading: chunk shape alone is not the win. Table-aware chunks without routing the question to tables score far below plain text (16.7%), and with routing they are only slightly ahead of plain text (70.0% vs 66.7%, a one-query difference out of 30). Caveats: the plain-text gold is defined by label-near-number proximity because rows no longer exist, which is a looser rule than the exact-row gold used for table-aware chunks; 30 queries on 15 companies; BM25 only (dense and rerank are in the retrieval table above).

## Judge calibration (30 Nov): 40 sentences labelled by a human against the cited passage only (`evals/calibration/label_sheet_done.csv`)
**Labeller:** Mohan Sai, one labeller, blind to the judge's answers. Rule: supported only if the cited passage states the sentence; extra detail not in the passage (a cause, a trend, a new-risk claim, a different year) means unsupported. Result: n=40, agreement 47.5%, Cohen's kappa 0.14 (human unsupported 35, judge unsupported 14). All 21 disagreements (items 1, 3, 5, 8, 10, 11, 12, 14, 20, 21, 25, 26, 27, 28, 29, 31, 33, 34, 38, 39, 40) are cases where the judge said supported and the human said unsupported; the human marked only 5 of 40 supported (items 4, 6, 15, 19, 22), all of which the judge also accepted. So the judge is far more lenient than a strict reading of the passage: it accepts sentences with causes, trends or "new risk" claims the passage does not state, advice sentences, and sentences whose cited passage is only a table or a list of citations. Kappa 0.14 is slight agreement. The prose "supported" shares in the tables above are therefore likely overstated. Limits: one labeller, 40 items, and passages in the sheet are shortened, so a few "unsupported" labels may reflect text the labeller could not see.

## Caveats
* One run per arm on dev; no spread measured. The final claim needs the held-out set run 3×, reporting min/max.
* The dev arms were not all run on the same day or code (see E1). The team arm was re-run on 30 Nov with the final code and the fixed scorer; C0, C1 and critic-off dev rows are from 25 Nov.
* Dev and held-out cases come from the same generator and cover a subset of the 60 companies (held-out: 28); Pranav's review marked 23 of 56 held-out questions OK and 33 Fix, with no written reasons; no question was changed (see HELDOUT_REVIEW.md).
* Cost: `usd_per_mtok` is now 0.65 (OpenRouter list prices: gpt-4.1-mini $0.40 in / $1.60 out, gpt-5-mini $0.25 in / $2.00 out per M tokens, at an assumed 80/20 input/output split, because only total tokens are logged). The per-case dollar figures printed by older runs used 1.0 and are about 1.5× too high; at 0.65 the dev cost per case is roughly $0.0015 (C0), $0.0067 (C1), $0.0050 (C2 critic off), $0.017 (C2 full).
* The LLM judge is weakly calibrated: Cohen's kappa 0.14 on 40 hand labels (see Judge calibration), so every prose "supported" share above is probably too high.
