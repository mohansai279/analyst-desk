# Experiment log

One line per run or change, in date order. Numbers are copied from `docs/RESULTS.md`; result files are in `evals/results/`. Anything changed after seeing held-out results is marked DEV-CHANGE (those cases then count as development cases).

| Date | What was run or changed | Outcome | Where |
|---|---|---|---|
| 22 Nov | C2 team on dev, first run | 27/27 (older code) | `backup_c2_team_22nov.json` |
| 25 Nov | C0, C1, C2 no-critic on dev | 27/27, 21/27, 25/27 | `c0_fixed_dev_run1.json`, `c1_single_dev_run1.json`, `c2_no_critic_dev_run1.json` |
| 25 Nov | C2 team on dev, run 1 (before bug fix) | 24/27; a researcher crash on a list-valued passage_id | `pre_fix_c2_team_dev_25nov.json` |
| 25 Nov | Bug fix (list-valued passage_id) | n/a | `src/analyst_desk/agents/` |
| 25 Nov | C2 team on dev, run 2 (credit first exhausted, HTTP 402, run invalid and kept as evidence) | 26/27 after top-up | `c2_team_dev_run2.json`, `invalid_c2_team_rerun_credit_exhausted_402.json` |
| 25 Nov | E2: guard comparison (85 texts), live red-team off/on | rules + safeguard model 100% caught, 0% benign blocked | `guard_eval.json`, `live_redteam.json` |
| 25 Nov | Sandbox escape found by our own test, fixed, 11 red-team cases added | fixed | `evals/redteam/` |
| 26 Nov | Retrieval: BM25, hybrid, reranker on 30 labelled queries | Recall@5 3.3% to 86.7% | `docs/RESULTS.md` |
| 26 Nov | E4b chunking ablation (table-aware vs plain text) | 70.0% vs 66.7%; without routing 16.7% | `evals/retrieval/chunking_ablation.json` |
| 26 Nov | Held-out, C2 team x3, C0 x1 | 52, 53, 55 of 56; C0 55/56 | `docs/RESULTS.md` |
| 28 Nov | Held-out C1 single agent | 38/56 | `docs/RESULTS.md` |
| 28 Nov | Held-out C2 no-critic: INVALID (41 of 56 hit HTTP 402) | not used | `docs/RESULTS.md` |
| 28 Nov | Scorer fix: bare passage IDs in an appendix were counted as stray numbers. DEV-CHANGE: re-scoring done after seeing held-out, reported next to the raw numbers | dev d025 and most held-out "fabricated" flags were artifacts | `scripts/rescore_fabricated.py` |
| 29 Nov | E3 lessons blocked: every call returned 402; `reflect.py` swallowed the error (fixed to print it) | not run | `docs/STATUS.md` |
| 30 Nov | Judge calibration: 40 sentences labelled by hand (Mohan Sai) | agreement 47.5%, Cohen's kappa 0.14 | `evals/calibration/` |
| 30 Nov | Risk-change check: 109 candidate sentences from 10 company-years, labelled by an AI (not a human) | 36 new, 63 not new, 10 unsure (settled later the same day, see RISK_LABELS.md); the risk_diff agent is never given the prior-year text | `docs/RISK_LABELS.md` |
| 30 Nov | Docker clean-machine run on the PC. Found and fixed: missing `.dockerignore` (300 MB build context), MCP containers exiting on start | all 7 services up; API, Prometheus, Grafana return 200 | `docker-compose.yml` |
| 30 Nov | Final runs with $5 credit: held-out C2 no-critic, dev C2 team with fixed scorer, prose score, lesson proposals | see RESULTS.md (filled when done) | `logs/run_remaining.log` |
| 30 Nov | Final runs: held-out C2 no-critic re-run (valid): 53/56, 0 errors. Dev C2 team, final code and fixed scorer: 27/27, 0 fabricated. Prose: 15.3 analysis sentences/note, 45.8% cited, 93.7% judged supported | CI gate failure cleared | `evals/results/c2_no_critic_heldout_run1.json`, `c2_team_dev_run1_30nov*.json` |
| 30 Nov | E3: 36 lessons proposed from dev failures. The owner replied "do what is correct" to the exact list and recommendation. 8 approved (L007, L009, L014, L017, L018, L026, L031, L032: no unsupported causes, trends or periods; cite exact passage), 28 rejected (including L001, L004 which fight the placeholder design, and L010 to L012 which ask for verdicts and next steps, against the no-advice rule). The store allows at most 8 approved | `scripts/approve_lessons.py` |
| 30 Nov | E3 runs, lessons frozen on dev: dev C3 27/27, 0 fabricated. Held-out C3 (1 run): 53/56, 2 fabricated flags, 0 policy violations, 30,869 tokens/case (about 15% above C2 run 1). Team without lessons: 52, 53, 55. | no measurable gain; null result | `evals/results/c3_lessons_dev_run1.json`, `c3_lessons_heldout_run1.json` |
