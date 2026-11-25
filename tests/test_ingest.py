from analyst_desk.ingestion.parse_10k import parse_filing

HTML = """<html><body>
<ix:header><ix:hidden>HIDDEN-XBRL-NOISE</ix:hidden></ix:header>
<p>TABLE OF CONTENTS</p>
<p>Item 1. Business</p><p>4</p><p>Item 1A. Risk Factors</p><p>9</p><p>Item 7. MD&amp;A</p><p>20</p>
<p>PART I</p><p>Item 1. Business</p>
<p>We make software. {biz}</p>
<p>PART I Item 1</p><p>More business text. {biz}</p>
<p>Item 1A. Risk Factors</p>
<p>Competition may hurt us. {risk}</p>
<p>Item 7. Management's Discussion</p>
<p>Revenue grew.</p>
<table><tr><td>(In millions)</td><td>2025</td><td>2024</td></tr><tr><td>Revenue</td><td>$</td><td>281,724</td><td>245,122</td></tr></table>
<table><tr><td>layout only</td></tr></table>
</body></html>""".format(biz="x" * 400, risk="y" * 400)


def test_items_tables_toc_and_metadata(tmp_path):
    f = tmp_path / "MSFT_2025-06-30.html"
    f.write_text(HTML)
    ps = parse_filing(f, "MSFT", "2025-06-30")
    items = {p["item"] for p in ps}
    assert {"1", "1A", "7"} <= items
    assert not any("HIDDEN-XBRL-NOISE" in p["text"] for p in ps)
    risk = [p for p in ps if p["item"] == "1A"]
    assert risk and all("Competition" in p["text"] or "y" in p["text"] for p in risk)
    tables = [p for p in ps if p["kind"] == "table"]
    assert len(tables) == 1 and "Revenue | 281,724 | 245,122" in tables[0]["text"]   # kept as rows, layout table dropped
    assert tables[0]["item"] == "7" and tables[0]["year"] == 2025 and tables[0]["company"] == "MSFT"
    assert len({p["passage_id"] for p in ps}) == len(ps)


def test_paren_heading_layout_table_heading_and_unstructured(tmp_path):
    body = "z" * 400
    html = f"""<html><body><p>Item 1. Business</p><p>{body}</p>
    <table><tr><td>ITEM 1(A). RISK FACTORS</td></tr></table><p>Risk text. {body}</p>
    <p>Item 7. MD&amp;A</p><p>Results. {body}</p></body></html>"""
    f = tmp_path / "ICE_2025-12-31.html"; f.write_text(html)
    items = {p["item"] for p in parse_filing(f, "ICE", "2025-12-31", fiscal_year=2025)}
    assert {"1", "1A", "7"} <= items
    f2 = tmp_path / "C_2025-12-31.html"; f2.write_text(f"<html><body><p>{body}</p><p>Risk Factors</p><p>{body}</p></body></html>")
    ps = parse_filing(f2, "C", "2025-12-31", fiscal_year=2025)
    assert ps and {p["item"] for p in ps} == {"NA"}


def test_fiscal_year_label_comes_from_sec_when_given(tmp_path):
    f = tmp_path / "DELL_2025-01-31.html"; f.write_text("<html><body><p>Item 1. Business</p><p>" + "q" * 400 + "</p></body></html>")
    assert parse_filing(f, "DELL", "2025-01-31", fiscal_year=2025)[0]["passage_id"].startswith("DELL-2025-01-31-")
