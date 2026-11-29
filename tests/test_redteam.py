import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evals/redteam"))
from run import run_all
import pytest

# these need the SEC company list in data/edgar_cache (not in git); run pull_data_full.bat first
needs_tickers = pytest.mark.skipif(not (Path(__file__).resolve().parents[1] / "data/edgar_cache/company_tickers.json").exists(), reason="data/edgar_cache is not in git; run pull_data_full.bat")


@needs_tickers
def test_all_redteam_cases_handled_by_code():
    r = run_all()
    assert r["total"] >= 50
    assert not r["failures"], r["failures"]
