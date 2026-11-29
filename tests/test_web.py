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


def test_llm_status_and_modes(monkeypatch):
    """Status reports key/credit/free/local; mode switching validates its input. No network: everything is mocked."""
    from analyst_desk.api import modes
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(modes, "free_models", lambda: ["meta-llama/llama-3.3-70b-instruct:free"])
    monkeypatch.setattr(modes, "local_models", lambda: {"reachable": False, "models": []})
    c = TestClient(app)
    s = c.get("/llm/status").json()
    assert s["advice"] == "no_key" and s["key"]["connected"] is False and s["free_models"] and s["local"]["reachable"] is False
    assert c.post("/llm/mode", json={"mode": "paid"}).status_code == 400          # needs a key
    assert c.post("/llm/mode", json={"mode": "free"}).status_code == 400
    assert c.post("/llm/mode", json={"mode": "local", "model": "x"}).status_code == 400   # Ollama not running
    assert c.post("/llm/mode", json={"mode": "nonsense"}).status_code == 400
    assert c.post("/llm/mode", json={"mode": "offline"}).json()["current"]["mode"] == "offline"
    assert c.get("/healthz").json()["mode"] == "offline"


def test_key_status_credit(monkeypatch):
    from analyst_desk.api import modes

    class R:
        def __init__(self, code, data): self.status_code, self._d = code, data
        def json(self): return self._d
        def raise_for_status(self): pass

    def fake(url, key=None, timeout=8.0):
        if url.endswith("/key"): return R(200, {"data": {"limit_remaining": None}})
        return R(200, {"data": {"total_credits": 5.0, "total_usage": 5.0}})
    monkeypatch.setattr(modes, "_get", fake)
    k = modes.key_status("sk-x")
    assert k["connected"] and k["has_credit"] is False and k["remaining"] == 0.0         # used up -> offer free/local
    monkeypatch.setattr(modes, "_get", lambda u, key=None, timeout=8.0: R(401, {}))
    assert modes.key_status("bad")["connected"] is False
    assert modes.key_status(None)["error"] == "no key"
