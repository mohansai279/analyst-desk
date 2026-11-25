"""Private-watchlist protection. The watchlist is never given to a model, so a leak could only come from the model guessing;
this check is the belt to that braces: a note may not name a watchlist ticker (or its common company name) unless the analyst's own
request or plan named it."""
from __future__ import annotations

import re


def watchlist_leaks(text: str, watchlist: list[str], allowed: list[str], names: dict[str, list[str]] | None = None) -> list[str]:
    """Return watchlist tickers that appear in `text` although the request/plan did not name them."""
    allow = {a.upper() for a in allowed}
    hits = []
    for t in watchlist:
        if t.upper() in allow:
            continue
        forms = [t] + list((names or {}).get(t.upper(), []))
        if any(re.search(r"(?<![A-Za-z])" + re.escape(f) + r"(?![A-Za-z])", text, re.I if len(f) > 4 else 0) for f in forms):
            hits.append(t.upper())
    return hits
