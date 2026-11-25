"""Cohen's kappa between a human labeller and the LLM judge. Usage: python scripts/kappa.py [evals/calibration/label_sheet_done.csv]"""
import csv, json, sys
from pathlib import Path
D = Path(__file__).resolve().parents[1] / "evals/calibration"
path = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "label_sheet_done.csv"
key = json.loads((D / "key.json").read_text()); pairs = []
for r in csv.reader(open(path, encoding="utf-8-sig")):
    if not r or not r[0].isdigit(): continue
    h = r[-1].strip().lower()
    if h in ("supported", "unsupported"): pairs.append((h, key[r[0]]))
n = len(pairs)
if n < 20: sys.exit(f"only {n} labelled rows; need at least 20")
po = sum(a == b for a, b in pairs) / n
pe = sum((sum(a == c for a, _ in pairs) / n) * (sum(b == c for _, b in pairs) / n) for c in ("supported", "unsupported"))
k = (po - pe) / (1 - pe) if pe < 1 else 1.0
print(f"n={n}  agreement={po:.1%}  Cohen's kappa={k:.2f}  (human unsupported {sum(a=='unsupported' for a,_ in pairs)}, judge unsupported {sum(b=='unsupported' for _,b in pairs)})")
