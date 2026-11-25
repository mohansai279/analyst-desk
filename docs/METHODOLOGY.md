# Design and evaluation methodology

1. **Start from the failure.** The requirement is that every number traces to an XBRL fact, so numbers are code-filled and code-verified; the model never types them.
2. **Add structure only where a simpler version fails.** Build C0 (fixed workflow) first, then C1 (single agent), C2 without critic, C2 with critic, C3 with lessons. Same model, tools and token budget across arms.
3. **Controlled comparison.** Dev set for building; held-out set for the final claim, kept out of git and unreadable by the agent; any change after seeing held-out results counts as dev; the final held-out run is repeated 3 times and the spread reported.
4. **Scoring by code first.** Success, fabricated numbers and verified share are computed by code. Prose support (no figures) is scored post hoc by a different judge model; the judge is calibrated against human labels with Cohen's kappa (`scripts/make_label_sheet.py`, `scripts/kappa.py`).
5. **Retrieval as its own experiment.** recall@5 on 30 labelled queries before/after each addition; chunking ablation (table-aware vs plain text, `scripts/ablate_chunking.py`).
6. **Security as layers with measured catch rates.** Rules, model guard, sandbox, output checks; guards compared on a stress set; red-team suite for injection and sandbox escape; E2 runs defences off and on.
7. **Report limits.** Small sets, single runs, shared-key credit limits and pending items are stated in RESULTS.md and STATUS.md.
