"""MCP server `edgar` (READ-only). Filings and XBRL facts, cached."""
from fastmcp import FastMCP

from .edgar_client import EdgarClient, STATS

mcp = FastMCP("edgar")
_client: EdgarClient | None = None


def client() -> EdgarClient:
    global _client
    if _client is None:
        _client = EdgarClient()
    return _client


@mcp.tool(annotations={"readOnlyHint": True})
def list_filings(cik: int) -> dict:
    """List a company's 10-K filings (accession, filing date, fiscal period end, URL)."""
    try:
        return {"ok": True, "filings": client().list_10k(cik)}
    except Exception as e:  # structured error, never a crash
        return {"ok": False, "error": type(e).__name__, "message": str(e)}


@mcp.tool(annotations={"readOnlyHint": True})
def get_xbrl_fact(cik: int, concept: str, taxonomy: str = "us-gaap", unit: str = "USD") -> dict:
    """Annual 10-K values for an XBRL concept (e.g. Revenues, OperatingIncomeLoss), each with a fact_id.

    Values are keyed by fiscal period end date. Units are returned as reported; nothing is rescaled.
    """
    try:
        rows = client().annual_facts(cik, concept, taxonomy, unit)
        if not rows:
            return {"ok": False, "error": "NotFound", "message": f"No annual {taxonomy}:{concept} ({unit}) for CIK {cik}"}
        return {"ok": True, "facts": rows}
    except Exception as e:
        return {"ok": False, "error": type(e).__name__, "message": str(e)}


@mcp.tool(annotations={"readOnlyHint": True})
def cache_stats() -> dict:
    """EDGAR cache hits vs network calls (for the dashboard)."""
    return {"ok": True, **STATS}


if __name__ == "__main__":
    mcp.run()
