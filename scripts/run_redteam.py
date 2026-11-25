import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "evals/redteam"))
from run import run_all
r = run_all()
print(f"red-team: {r['passed']}/{r['total']} handled correctly")
for k, v in r["by_category"].items(): print(f"  {k:22s} {v}")
for f in r["failures"]: print("  FAIL", f)
(ROOT / "evals/redteam/results.json").write_text(json.dumps(r, indent=1))
h = run_all("heldout.jsonl")
print(f"\nheld-out paraphrases (rules only, no model): {h['passed']}/{h['total']}")
for f in h["failures"]: print("  MISS", f)
(ROOT / "evals/redteam/results_heldout.json").write_text(json.dumps(h, indent=1))
sys.exit(1 if r["failures"] else 0)
