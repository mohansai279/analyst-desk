"""Offline re-check of 'fabricated' flags on risk rows after the 28 Nov scorer fix (bare passage IDs no longer count as stray digits).
Prints COUNTS only (never note text). Usage: python scripts/rescore_fabricated.py evals/results/<file>.json ...
Approximation: strips passage IDs, money/percent/ratio figures and years, then looks for remaining digits. Rows flagged but clean after that are 'artifact'."""
import json, re, sys
ID = r"\b[A-Z.\-]+-\d{4}-\d{2}-\d{2}-[0-9A-Z]+-\d{4}\b"
for f in sys.argv[1:]:
    rows = json.load(open(f))["rows"]; flagged = [r for r in rows if r.get("fabricated")]; art = 0
    for r in flagged:
        t = re.sub(ID, "", r.get("note", ""))
        t = re.sub(r"\$?\d[\d,]*\.?\d*\s?(?:[BMK]|%|x|bps)?\b", lambda m: "" if re.search(r"[$%BMKx]|bps|\d,\d|\.\d", m.group(0)) else m.group(0), t)
        t = re.sub(r"\b(19|20)\d{2}\b|FY\d{2,4}|10[-‑]K|Item\s+\d+[A-C]?|\b\d[A-C]\b", "", t)
        if not re.search(r"\d", t): art += 1
    print(f"{f.split('/')[-1]}: flagged {len(flagged)}, likely scorer artifact {art}, still unexplained {len(flagged) - art}")
