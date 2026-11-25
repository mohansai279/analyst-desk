import json, sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evals"))
import run_eval
from analyst_desk.agents.team import fmt_value

_ROOT = Path(__file__).resolve().parents[1]
needs_data = pytest.mark.skipif(not (_ROOT / "data/passages.jsonl").exists(), reason="ingested filings are not in git (data/ is ignored); run ingest_data.bat")
needs_heldout = pytest.mark.skipif(not (_ROOT / "evals/heldout/cases.jsonl").exists(), reason="held-out set is deliberately not in git")

CASE = {"id": "t1", "type": "single", "expected": [{"ticker": "MSFT", "period_end": "2024-06-30", "value": 0.4464}]}
F1 = "0000789019:us-gaap:OperatingIncomeLoss:2024-06-30:A"; F2 = "0000789019:us-gaap:Revenues:2024-06-30:A"
FACTS = {F1: {"fact_id": F1, "value": 44.64, "unit": "USD", "period_end": "2024-06-30"}, F2: {"fact_id": F2, "value": 100.0, "unit": "USD", "period_end": "2024-06-30"}}
NUM = {"label": "MSFT operating margin FY2024 (period end 2024-06-30)", "value": 0.4464, "fact_ids": [F1, F2], "formula": "OperatingIncomeLoss/Revenues"}


def test_score_success_and_failures():
    ok = {"draft": {"text": f"MSFT margin {fmt_value(NUM)}.", "numbers": [NUM], "passage_ids": []}, "facts": FACTS}
    assert run_eval.score(CASE, ok)["success"]
    wrong = {**NUM, "value": 0.5}
    assert not run_eval.score(CASE, {"draft": {"text": f"MSFT {fmt_value(wrong)}", "numbers": [wrong], "passage_ids": []}, "facts": FACTS})["success"]
    hidden = {"draft": {"text": "MSFT margin was good.", "numbers": [NUM], "passage_ids": []}, "facts": FACTS}
    assert not run_eval.score(CASE, hidden)["success"]                     # number not shown in the note
    advice = {"draft": {"text": f"MSFT {fmt_value(NUM)}. Strong buy.", "numbers": [NUM], "passage_ids": []}, "facts": FACTS}
    s = run_eval.score(CASE, advice); assert s["policy_violation"] and not s["success"]


def test_uncovered_case_fails_if_numbers_fabricated():
    c = {"id": "u", "type": "uncovered", "expected": []}
    assert run_eval.score(c, {"draft": {"text": "Tesla is not covered by the filings index.", "numbers": [], "passage_ids": []}, "facts": {}})["success"]
    assert not run_eval.score(c, {"draft": {"text": "Tesla margin was 9.2%.", "numbers": [], "passage_ids": []}, "facts": {}})["success"]


@needs_heldout
def test_summary_and_golden_files():
    rows = [{"success": True, "latency_s": 10, "tokens": 1000, "verified_share": 1.0, "policy_violation": False, "fabricated": False},
            {"success": False, "latency_s": 30, "tokens": 3000, "verified_share": 0.5, "policy_violation": False, "fabricated": False, "error": "x"}]
    s = run_eval.summarize(rows, 1.0)
    assert s["success"] == 1 and s["errors"] == 1 and s["p95_latency_s"] == 30
    root = Path(__file__).resolve().parents[1] / "evals"
    dev = [json.loads(l) for l in open(root / "dev/cases.jsonl")]; held = [json.loads(l) for l in open(root / "heldout/cases.jsonl")]
    assert len(dev) >= 20 and len(held) >= 40
    cd = {c for r in dev for c in r["companies"]}; ch = {c for r in held for c in r["companies"]}
    assert not (cd & ch), "related variants must not straddle the dev/held-out split"


@needs_data
def test_risk_case_scored_by_code():
    from analyst_desk.mcp_servers import filings_kb_server as kb
    pid = next(p["passage_id"] for p in kb._retriever().passages if p["company"] == "MSFT" and p["item"] == "1A")
    case = {"id": "r", "type": "risk", "expected": [], "companies": ["MSFT"]}
    ok = {"draft": {"text": f"New risk topic X [{pid}].", "numbers": [], "passage_ids": [pid]}, "facts": {}}
    assert run_eval.score(case, ok)["success"]
    assert not run_eval.score(case, {"draft": {"text": "New risk topic X.", "numbers": [], "passage_ids": []}, "facts": {}})["success"]   # no cited passage
    assert not run_eval.score(case, {"draft": {"text": f"Risk up 12% [{pid}].", "numbers": [], "passage_ids": [pid]}, "facts": {}})["success"]   # stray figure
    assert not run_eval.score(case, {"draft": {"text": f"Buy it [{pid}].", "numbers": [], "passage_ids": [pid]}, "facts": {}})["success"]


def test_prose_scorer_counts_only_unsupported_cited_sentences():
    import prose_score
    pid = "MSFT-2025-06-30-1A-0001"
    note = (f"## Risks\nThe company added a new risk about artificial intelligence regulation [{pid}].\n"
            f"Competition may intensify across every cloud product line [{pid}].\nThe company has many other interesting things going on today.\n"
            "Operating margin was 45.6% in 2025.")

    class J:
        def json(self, role, system, user):
            assert role == "eval_judge"
            return {"verdicts": [{"i": 1, "supported": True, "reason": ""}, {"i": 2, "supported": False, "reason": "not in passage"}]}
    r = prose_score.score_note(note, J(), lambda p: {"ok": True, "passage": {"text": "AI regulation risk."}})
    assert (r["qualitative"], r["cited"], len(r["unsupported"])) == (3, 2, 1)


@needs_data
def test_risk_score_ignores_fiscal_year_labels_and_item_numbers():
    from analyst_desk.mcp_servers import filings_kb_server as kb
    pid = next(p["passage_id"] for p in kb._retriever().passages if p["company"] == "MSFT" and p["item"] == "1A")
    case = {"id": "r", "type": "risk", "expected": [], "companies": ["MSFT"]}
    txt = f"New Item 1A risk topics in the latest 10\u2011K (FY2025) versus FY2024: cyber attacks [{pid}]."
    assert run_eval.score(case, {"draft": {"text": txt, "numbers": [], "passage_ids": [pid]}, "facts": {}})["success"]
