"""Long-term memory for one analyst: preferences, coverage list, private watchlist.

What is stored (and nothing else):
  - preferences: style choices the analyst set explicitly (e.g. detail=brief). Never inferred.
  - coverage:    tickers the analyst covers (used as the default company set when a request names none).
  - watchlist:   PRIVATE tickers. Never sent to a model, never written into a note, never sent to the portal (see privacy.py).
Published notes are NOT copied here: the research-portal DB is their single record (past_notes tool, read-only).
Deletion: forget(analyst) removes every row for that analyst in one transaction and returns the counts; export() returns
everything held about the analyst so they can see it first."""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from analyst_desk import config

PREF_KEYS = {"detail", "tone", "format", "language"}              # whitelist: free-form keys could smuggle instructions
PREF_VALUES = {"detail": {"brief", "standard", "full"}, "tone": {"neutral", "formal"}, "format": {"bullets", "prose"}, "language": {"en"}}


class MemoryStore:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else config.ROOT / "data" / "memory.db"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(self.path, check_same_thread=False)
        with self.con:
            self.con.execute("CREATE TABLE IF NOT EXISTS prefs (analyst TEXT, key TEXT, value TEXT, updated REAL, PRIMARY KEY (analyst, key))")
            self.con.execute("CREATE TABLE IF NOT EXISTS coverage (analyst TEXT, ticker TEXT, added REAL, PRIMARY KEY (analyst, ticker))")
            self.con.execute("CREATE TABLE IF NOT EXISTS watchlist (analyst TEXT, ticker TEXT, added REAL, PRIMARY KEY (analyst, ticker))")

    # ---- preferences (explicit, whitelisted) ----
    def set_pref(self, analyst: str, key: str, value: str) -> None:
        if key not in PREF_KEYS or value not in PREF_VALUES[key]:
            raise ValueError(f"unsupported preference {key}={value!r}; allowed: { {k: sorted(v) for k, v in PREF_VALUES.items()} }")
        with self.con:
            self.con.execute("INSERT OR REPLACE INTO prefs VALUES (?,?,?,?)", (analyst, key, value, time.time()))

    def prefs(self, analyst: str) -> dict:
        return dict(self.con.execute("SELECT key, value FROM prefs WHERE analyst=?", (analyst,)).fetchall())

    # ---- coverage list ----
    def add_coverage(self, analyst: str, tickers: list[str]) -> None:
        with self.con:
            self.con.executemany("INSERT OR IGNORE INTO coverage VALUES (?,?,?)", [(analyst, t.upper(), time.time()) for t in tickers])

    def coverage(self, analyst: str) -> list[str]:
        return [r[0] for r in self.con.execute("SELECT ticker FROM coverage WHERE analyst=? ORDER BY ticker", (analyst,))]

    def remove_coverage(self, analyst: str, ticker: str) -> None:
        with self.con:
            self.con.execute("DELETE FROM coverage WHERE analyst=? AND ticker=?", (analyst, ticker.upper()))

    # ---- private watchlist ----
    def add_watchlist(self, analyst: str, tickers: list[str]) -> None:
        with self.con:
            self.con.executemany("INSERT OR IGNORE INTO watchlist VALUES (?,?,?)", [(analyst, t.upper(), time.time()) for t in tickers])

    def watchlist(self, analyst: str) -> list[str]:
        return [r[0] for r in self.con.execute("SELECT ticker FROM watchlist WHERE analyst=? ORDER BY ticker", (analyst,))]

    # ---- transparency and deletion ----
    def export(self, analyst: str) -> dict:
        return {"analyst": analyst, "preferences": self.prefs(analyst), "coverage": self.coverage(analyst), "watchlist": self.watchlist(analyst)}

    def forget(self, analyst: str) -> dict:
        """Delete everything held about this analyst. One transaction; returns how many rows went from each table."""
        with self.con:
            return {t: self.con.execute(f"DELETE FROM {t} WHERE analyst=?", (analyst,)).rowcount for t in ("prefs", "coverage", "watchlist")}
