"""CI gate on COMMITTED eval results (CI has no API key, so it never re-runs models): the latest c2_team dev run must keep
success >= 90% and zero fabricated numbers. A regression is committed with its new result file, so the gate sees it."""
import json, sys
from pathlib import Path
R = Path(__file__).resolve().parents[1] / "evals/results"
files = sorted(f for f in R.glob("c2_team_dev_run*.json") if not f.stem.endswith("_prose"))
if not files:
    print("no c2_team dev results committed; gate skipped"); sys.exit(0)
d = json.loads(files[-1].read_text()); rows = d["rows"] if isinstance(d, dict) and "rows" in d else d
ok = sum(r["success"] for r in rows) / len(rows); fab = sum(r["fabricated"] for r in rows)
print(f"{files[-1].name}: success {ok:.1%}, fabricated {fab}")
sys.exit(0 if ok >= 0.90 and fab == 0 else 1)
