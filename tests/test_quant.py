from analyst_desk.agents import quant
from analyst_desk.graph.verify import verify_numbers
from analyst_desk.mcp_servers.edgar_client import EdgarClient


def facts_json(concept_rows):
    return {"facts": {"us-gaap": {c: {"units": {"USD": rows}} for c, rows in concept_rows.items()}}}


def row(start, end, val, accn):
    return {"start": start, "end": end, "val": val, "accn": accn, "form": "10-K", "filed": end[:4] + "-12-01"}


MSFT = facts_json({  # FYE June
    "Revenues": [row("2022-07-01", "2023-06-30", 211915e6, "m23"), row("2023-07-01", "2024-06-30", 245122e6, "m24")],
    "OperatingIncomeLoss": [row("2022-07-01", "2023-06-30", 88523e6, "m23"), row("2023-07-01", "2024-06-30", 109433e6, "m24")],
})
GOOG = facts_json({  # FYE December
    "Revenues": [row("2023-01-01", "2023-12-31", 307394e6, "g23"), row("2024-01-01", "2024-12-31", 350018e6, "g24")],
    "OperatingIncomeLoss": [row("2023-01-01", "2023-12-31", 84293e6, "g23"), row("2024-01-01", "2024-12-31", 112390e6, "g24")],
})


def client(tmp_path):
    data = {"0000000001": MSFT, "0000000002": GOOG}
    return EdgarClient(cache_dir=tmp_path, fetch=lambda u: data[u.rsplit("CIK", 1)[1][:10]])


def test_margins_flag_fiscal_year_mismatch_and_verify(tmp_path):
    r = quant.compare_companies(client(tmp_path), {"MSFT": 1, "GOOGL": 2}, years=2)
    assert r["alignment_note"] and "differ" in r["alignment_note"]
    m24 = [n for n in r["numbers"] if n["label"].startswith("MSFT") and "FY2024" in n["label"]][0]
    assert abs(m24["value"] - 109433 / 245122) < 1e-9
    assert verify_numbers({"text": "", "numbers": r["numbers"], "passage_ids": []}, r["facts"]) == []


def test_verifier_catches_wrong_derived_number(tmp_path):
    r = quant.compare_companies(client(tmp_path), {"MSFT": 1}, years=1)
    r["numbers"][0]["value"] = 0.99   # planted wrong margin
    issues = verify_numbers({"text": "", "numbers": r["numbers"], "passage_ids": []}, r["facts"])
    assert issues and "stated 0.99" in issues[0]


def test_ticker_resolution_reports_unknown(tmp_path):
    c = EdgarClient(cache_dir=tmp_path, fetch=lambda u: {"0": {"cik_str": 789019, "ticker": "MSFT", "title": "MICROSOFT"}})
    found, missing = c.resolve(["msft", "NOPE"])
    assert found == {"msft": 789019} and missing == ["NOPE"]


def test_list_10k_fetches_only_pages_covering_10k_dates(tmp_path):
    def blk(forms, dates):
        n = len(forms)
        return {"form": forms, "accessionNumber": [f"a{d}" for d in dates], "filingDate": dates, "reportDate": dates,
                "primaryDocument": ["x.htm"] * n}
    fetched = []
    pages = {
        "https://data.sec.gov/submissions/CIK0000000009.json": {"filings": {
            "recent": blk(["10-Q", "10-K"], ["2025-09-30", "2025-12-31"]),
            "files": [{"name": "p1.json", "filingFrom": "2025-01-01", "filingTo": "2025-06-30"},
                      {"name": "p2.json", "filingFrom": "2024-01-01", "filingTo": "2024-12-31"},
                      {"name": "p3.json", "filingFrom": "2023-01-01", "filingTo": "2023-12-31"}]}},
        "https://data.sec.gov/submissions/p2.json": blk(["10-K"], ["2024-12-31"]),
        "https://data.sec.gov/submissions/p3.json": blk(["10-K"], ["2023-12-31"]),
        "https://data.sec.gov/api/xbrl/companyfacts/CIK0000000009.json": {"facts": {"us-gaap": {"Revenues": {"units": {"USD": [
            {"accn": "a2025-12-31", "filed": "2025-12-31", "form": "10-K"},
            {"accn": "a2024-12-31", "filed": "2024-12-31", "form": "10-K"},
            {"accn": "a2023-12-31", "filed": "2023-12-31", "form": "10-K"}]}}}}},
    }
    c = EdgarClient(cache_dir=tmp_path, fetch=lambda u: (fetched.append(u) or pages[u]))
    assert [r["report_date"] for r in c.list_10k(9, at_least=3)] == ["2025-12-31", "2024-12-31", "2023-12-31"]
    assert not any("p1.json" in u for u in fetched), "must not fetch pages that cover no 10-K filing date"


def test_picks_concept_with_latest_data_not_first_that_exists(tmp_path):
    old_tag = facts_json({"Revenues": [row("2009-07-01", "2010-06-30", 62484e6, "o10")]})["facts"]["us-gaap"]
    new = facts_json({
        "RevenueFromContractWithCustomerExcludingAssessedTax": [row("2023-07-01", "2024-06-30", 245122e6, "n24")],
        "OperatingIncomeLoss": [row("2009-07-01", "2010-06-30", 24098e6, "o10"), row("2023-07-01", "2024-06-30", 109433e6, "n24")],
    })
    new["facts"]["us-gaap"].update(old_tag)
    c = EdgarClient(cache_dir=tmp_path, fetch=lambda u: new)
    r = quant.ratio_by_year(c, "MSFT", 1, quant.OPERATING_INCOME, quant.REVENUE, years=3)
    assert [n["label"][:25] for n in r["numbers"] if n["formula"]] == ["MSFT operating margin FY2024"[:25]]
    assert "RevenueFromContract" in r["numbers"][0]["formula"]


def test_fiscal_year_uses_earliest_filing_across_all_concepts(tmp_path):
    # Concept A (seen first) only appears as a comparative in the NEXT year's 10-K (fy=2025); concept B has the original (fy=2024).
    def r(end, fy, filed, accn):
        return {"start": "2023-02-04", "end": end, "val": 1, "accn": accn, "form": "10-K", "fy": fy, "fp": "FY", "filed": filed}
    data = {"facts": {"us-gaap": {
        "ConceptA": {"units": {"USD": [r("2024-02-02", 2025, "2025-03-25", "n")]}},
        "ConceptB": {"units": {"USD": [r("2024-02-02", 2024, "2024-03-25", "o")]}}}}}
    c = EdgarClient(cache_dir=tmp_path, fetch=lambda u: data)
    assert c.fiscal_year(1, "2024-02-02") == 2024


def test_components_exposed_as_direct_claims_and_verify():
    from analyst_desk.agents.quant import ratio_by_year
    class C:
        def annual_facts(self, cik, concept):
            mk = lambda e, v: {"fact_id": f"0:us-gaap:{concept}:{e}:A", "value": v, "unit": "USD", "period_end": e, "fiscal_year": None}
            return [mk("2024-12-31", 20.0)] if concept == "OperatingIncomeLoss" else [mk("2024-12-31", 100.0)] if concept == "Revenues" else []
    r = ratio_by_year(C(), "XYZ", 1, ["OperatingIncomeLoss"], ["Revenues"], years=1)
    by = {" ".join(n["label"].split()[1:3]): n for n in r["numbers"]}
    assert by["operating margin"]["value"] == 0.2 and by["revenue FY2024"]["value"] == 100.0 and by["revenue FY2024"]["formula"] is None
    assert by["operating income"]["value"] == 20.0
    assert verify_numbers({"text": "", "numbers": r["numbers"], "passage_ids": []}, r["facts"]) == []
