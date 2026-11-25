import pytest

from analyst_desk.mcp_servers import portal_server as portal
from analyst_desk.mcp_servers.edgar_client import EdgarClient, STATS
from analyst_desk.mcp_servers import sandbox_server as sb

COMPANYFACTS = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": [
    # FY2024 value appears in the FY2024 10-K and again as a comparative in the FY2025 10-K; latest filing wins
    {"start": "2023-07-01", "end": "2024-06-30", "val": 245122, "accn": "A-24", "form": "10-K", "filed": "2024-07-30"},
    {"start": "2023-07-01", "end": "2024-06-30", "val": 245122, "accn": "A-25", "form": "10-K", "filed": "2025-07-30"},
    {"start": "2024-04-01", "end": "2024-06-30", "val": 64727, "accn": "Q", "form": "10-Q", "filed": "2024-07-30"},
]}}}}}


def test_edgar_annual_facts_and_cache(tmp_path):
    calls = []
    c = EdgarClient(cache_dir=tmp_path, fetch=lambda u: (calls.append(u) or COMPANYFACTS))
    rows = c.annual_facts(789019, "Revenues")
    assert len(rows) == 1 and rows[0]["period_end"] == "2024-06-30" and rows[0]["accession"] == "A-25"
    assert rows[0]["fact_id"].startswith("0000789019:us-gaap:Revenues:2024-06-30")
    c.annual_facts(789019, "Revenues")
    assert len(calls) == 1, "second call must come from cache"


def test_sandbox_computes_and_blocks_network():
    ok = sb.run_python("import json; print(json.dumps(round(100/245,4)))")
    assert ok["ok"] and ok["result"] == 0.4082
    assert not sb.run_python("import socket; socket.socket()")["ok"]
    sb.config.load()["sandbox"]["timeout_s"] = 2
    t = sb.run_python("while True: pass")
    assert t["error"] == "Timeout"


def test_publish_refuses_changed_note(tmp_path, monkeypatch):
    monkeypatch.setattr(portal.config, "ROOT", tmp_path)
    note = {"text": "x", "numbers": [], "passage_ids": []}
    h = portal.payload_hash(note)
    assert portal.do_publish("msft", {**note, "text": "y"}, h)["error"] == "ApprovalMismatch"
    assert portal.do_publish("msft", note, h)["ok"]


def test_quant_node_reads_metric_and_years_from_request(monkeypatch):
    import analyst_desk.agents.quant as q
    seen = {}
    monkeypatch.setattr(q, "compare_companies", lambda client, ciks, years=3, metric="operating_margin":
                        seen.update(years=years, metric=metric) or {"facts": {}, "numbers": [], "alignment_note": None})
    from analyst_desk.graph.build import quant
    import analyst_desk.mcp_servers.edgar_client as ec
    monkeypatch.setattr(ec.EdgarClient, "resolve", lambda self, t: ({"MSFT": 1}, []))
    quant({"request": "How did MSFT's net margin change over the last five fiscal years?", "plan": {"companies": ["MSFT"]}})
    assert seen == {"years": 5, "metric": "net_margin"}


def test_quant_refuses_stale_denominator(monkeypatch):
    import pytest
    import analyst_desk.agents.quant as q
    rows = lambda ends: [{"fact_id": f"x:{e}", "value": 10.0, "unit": "USD", "period_end": e, "fiscal_year": None} for e in ends]
    class C:
        def annual_facts(self, cik, concept):
            return rows([f"{y}-12-31" for y in range(2012, 2026)]) if concept == "NetIncomeLoss" else \
                   rows(["2012-12-31", "2013-12-31", "2014-12-31"]) if concept in q.REVENUE[:1] else []
    with pytest.raises(LookupError, match="stale"):
        q.ratio_by_year(C(), "MS", 1, ["NetIncomeLoss"], ["Revenues"], years=3, name="net margin")
