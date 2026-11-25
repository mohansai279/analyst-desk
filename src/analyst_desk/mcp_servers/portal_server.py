"""MCP server `research-portal`. past_notes is READ; publish_note is the ONLY WRITE tool in the system.

Approval is tied to the exact payload: the gate computes sha256 of the note, the analyst approves that hash,
and publish_note recomputes it. Any edit after approval changes the hash and the write is refused.
"""
import hashlib
import json
import sqlite3
import time
from pathlib import Path

from fastmcp import FastMCP

from analyst_desk import config

mcp = FastMCP("research-portal")


def payload_hash(note: dict) -> str:
    return hashlib.sha256(json.dumps(note, sort_keys=True).encode()).hexdigest()


def _db() -> sqlite3.Connection:
    path = Path(config.ROOT / config.load()["portal"]["db_path"])
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, ticker TEXT, created REAL, hash TEXT, note TEXT)")
    return con


def do_past_notes(ticker: str, limit: int = 5) -> dict:
    con = _db()
    rows = con.execute("SELECT id, created, hash, note FROM notes WHERE ticker=? ORDER BY created DESC LIMIT ?",
                       (ticker.upper(), limit)).fetchall()
    return {"ok": True, "notes": [{"id": r[0], "created": r[1], "hash": r[2], "note": json.loads(r[3])} for r in rows]}


@mcp.tool(annotations={"readOnlyHint": True})
def past_notes(ticker: str, limit: int = 5) -> dict:
    """Previously published notes for a ticker, newest first (for 'what changed since our last note?')."""
    return do_past_notes(ticker, limit)


def purge_old_notes(days: int) -> int:
    """Retention policy (docs/MEMORY_POLICY.md): published notes older than `days` are deleted. Not an MCP tool: no agent can call it."""
    con = _db()
    with con:
        return con.execute("DELETE FROM notes WHERE created < ?", (time.time() - days * 86400,)).rowcount


def do_publish(ticker: str, note: dict, approved_hash: str) -> dict:
    actual = payload_hash(note)
    if actual != approved_hash:
        return {"ok": False, "error": "ApprovalMismatch",
                "message": "note changed after approval; re-approve the exact payload"}
    con = _db()
    with con:
        cur = con.execute("INSERT INTO notes (ticker, created, hash, note) VALUES (?,?,?,?)",
                          (ticker.upper(), time.time(), actual, json.dumps(note)))
    return {"ok": True, "id": cur.lastrowid, "hash": actual}


@mcp.tool(annotations={"readOnlyHint": False, "destructiveHint": False})
def publish_note(ticker: str, note: dict, approved_hash: str) -> dict:
    """WRITE. Publish a note. Refused unless approved_hash equals the hash of this exact note."""
    return do_publish(ticker, note, approved_hash)


if __name__ == "__main__":
    mcp.run()
