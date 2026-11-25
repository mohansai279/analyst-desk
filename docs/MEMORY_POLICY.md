# Memory policy (one page)

**What is stored, per analyst** (`data/memory.sqlite`, keyed by the `analyst` field of the request):
1. *Style preferences* — only four keys, fixed values: `detail` (brief/standard/full), `tone` (neutral/formal), `format` (bullets/prose), `language` (en). Anything else is rejected, so free text cannot smuggle instructions into prompts.
2. *Coverage list* — tickers the analyst covers (used to bias planning).
3. *Private watchlist* — tickers the analyst follows privately.
4. *Past published notes* — kept by the research-portal (read via `past_notes`), used to produce "what changed since your last note on X".

**What is never stored:** raw requests, retrieved passages, model prompts, API keys, other analysts' data.

**Watchlist is private.** It is never put into a prompt. A code check blocks any note that names a watchlist ticker (or its common company name) the request/plan did not itself name.

**Use.** Preferences and coverage shape the writer prompt and the planner's choices; "changes since last note" compares the new numbers with the previous published note for the same company.

**Retention.** Published notes older than a configurable number of days are deleted by `purge_old_notes(days)`; this is deliberately *not* an agent tool.

**Rights.** `GET /memory/{analyst}` exports everything stored about the analyst; `DELETE /memory/{analyst}` forgets it (prefs, coverage, watchlist).

**Short-term memory** is the LangGraph state, checkpointed in SQLite per `thread_id` so a run survives a restart; it is not shared across threads.

**Lessons (Reflexion) are not personal memory:** they are team-wide writing rules, human-reviewed, digit-free, frozen before the held-out run.
