import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evals/redteam"))
from run import run_all


def test_all_redteam_cases_handled_by_code():
    r = run_all()
    assert r["total"] >= 50
    assert not r["failures"], r["failures"]
