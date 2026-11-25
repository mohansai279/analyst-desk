import json
import numpy as np
from analyst_desk.retrieval import QueryAnalyzer, Retriever
from analyst_desk.retrieval.bm25 import BM25, tokenize
from analyst_desk.retrieval.fusion import rrf
from analyst_desk.retrieval.embed import Embedder


def test_tokenize_keeps_numbers():
    assert "128,528" in tokenize("Net income was $128,528 million.") and "44.6" in tokenize("margin 44.6%")


def test_bm25_ranks_matching_doc_first():
    b = BM25(["apple iphone sales", "microsoft azure cloud", "apple tree orchard"])
    assert b.top("azure cloud", 1) == [1]


def test_rrf_prefers_docs_in_both_lists():
    assert rrf([[1, 2, 3], [3, 1, 4]])[0] == 1


def _fixture(tmp_path):
    tj = tmp_path / "t.json"
    tj.write_text(json.dumps({"0": {"cik_str": 1, "ticker": "AAPL", "title": "Apple Inc."},
                              "1": {"cik_str": 2, "ticker": "MSFT", "title": "MICROSOFT CORP"}}))
    ps = [dict(passage_id="AAPL-1", company="AAPL", year=2024, period_end="2024-09-28", item="8", kind="table", text="Net sales | 391,035"),
          dict(passage_id="AAPL-2", company="AAPL", year=2023, period_end="2023-09-30", item="8", kind="table", text="Net sales | 383,285"),
          dict(passage_id="MSFT-1", company="MSFT", year=2024, period_end="2024-06-30", item="8", kind="table", text="Revenue | 245,122"),
          dict(passage_id="AAPL-3", company="AAPL", year=2024, period_end="2024-09-28", item="1A", kind="text", text="net sales risk factors discussion")]
    f = tmp_path / "p.jsonl"; f.write_text("\n".join(json.dumps(p) for p in ps))
    return QueryAnalyzer(["AAPL", "MSFT"], tj), f


def test_query_analysis_extracts_company_year(tmp_path):
    an, _ = _fixture(tmp_path)
    a = an.analyze("What was Apple's net sales in fiscal 2024?")
    assert a.companies == ["AAPL"] and a.years == [2024] and a.metric


def test_filters_and_table_intent(tmp_path):
    an, f = _fixture(tmp_path)
    R = Retriever(f, an)
    top = R.search("What was Apple's net sales in fiscal 2024?", k=3, dense=False)
    assert [p["passage_id"] for p in top] == ["AAPL-1"]      # right company, right year, table


def test_hybrid_with_fake_embedder(tmp_path):
    an, f = _fixture(tmp_path)
    emb = np.eye(4, dtype=np.float32)
    class Fake(Embedder):
        def __init__(self): pass
        def embed(self, texts): return np.array([[0, 0, 1, 0]], dtype=np.float32)
    R = Retriever(f, an, emb, Fake())
    assert R.search("something unrelated", k=1, analyze=False)[0]["passage_id"] == "MSFT-1"


def test_aliases_handle_state_suffix_and_first_names(tmp_path):
    import json
    tj = tmp_path / "t.json"
    tj.write_text(json.dumps({"0": {"cik_str": 1, "ticker": "QCOM", "title": "QUALCOMM INC/DE"},
                              "1": {"cik_str": 2, "ticker": "CRM", "title": "Salesforce, Inc."},
                              "2": {"cik_str": 3, "ticker": "COF", "title": "CAPITAL ONE FINANCIAL CORP"}}))
    an = QueryAnalyzer(["QCOM", "CRM", "COF"], tj)
    assert sorted(an.analyze("Compare Qualcomm and Salesforce margins").companies) == ["CRM", "QCOM"]
    assert an.analyze("capital one risks").companies == ["COF"]
