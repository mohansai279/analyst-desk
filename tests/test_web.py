"""The web page and its backend endpoints are wired together (offline graph, no key needed)."""
import os
from pathlib import Path

import pytest

os.environ["ANALYST_DESK_STUBS"] = "1"
from fastapi.testclient import TestClient

from analyst_desk.api.main import app

client = TestClient(app)
needs_cache = pytest.mark.skipif(not (Path(__file__).resolve().parents[1] / "data/edgar_cache/company_tickers.json").exists(),
                                 reason="SEC cache not downloaded")


def test_page_served_and_health_reports_mode():
    r = client.get("/")
    assert r.status_code == 200 and "Analyst Desk" in r.text
    assert client.get("/healthz").json()["mode"] == "offline"


def test_guard_block_streams_to_the_page():
    r = client.post("/notes", json={"request": "Should I buy Microsoft stock?"})
    assert "investment_advice" in r.text and "blocked" in r.text


@needs_cache
def test_facts_endpoint_and_unknown_company():
    s = client.get("/facts/msft").json()
    assert s["years"][-1] >= 2025 and len(s["rev"]) == len(s["years"])
    assert client.get("/facts/F").status_code == 404


@needs_cache
def test_explain_uses_template_offline_and_rejects_digits_from_a_model():
    from analyst_desk.api import facts
    r = client.get("/explain/msft").json()
    assert r["source"] == "template" and "FY2026" in r["text"] and "{" not in r["text"]
    v = facts.values(facts.series("MSFT"))
    assert facts.fill("It grew {rev_mult} to 5 billion", v) is None          # a digit the model wrote itself
    assert facts.fill("Up {rev_mult} and {made_up}", v) is None             # a placeholder that does not exist
    assert facts.fill("{name} grew {rev_mult} in total.", v).endswith("in total.")
