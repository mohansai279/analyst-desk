"""Why did reflect.py propose nothing? Runs the same steps but PRINTS errors and rejection reasons.  python scripts/reflect_debug.py evals/results/<dev file>.json"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "src"))
from analyst_desk.llm import LLM
from analyst_desk.reflexion.lessons import PROMPT, validate
rows = json.load(open(sys.argv[1]))["rows"]
failed = [r for r in rows if r.get("critic_issue_texts") or not r.get("success")][:12]
print("failed rows:", [r["id"] for r in failed])
llm = LLM(budget_tokens=10**9)
for r in failed:
    issues = "; ".join(str(i)[:200] for i in r.get("critic_issue_texts", [])[:4]) or "case failed the success check"
    try:
        out = llm.json("supervisor", PROMPT, f"Case {r['id']} ({r['type']}). Complaints: {issues}\nNote excerpt: {(r.get('note') or '')[:600]}")
        print(r["id"], "RAW:", json.dumps(out)[:500])
        for t in out.get("lessons", [])[:3]:
            print("   ", repr(t)[:200], "->", validate(" ".join(str(t).split())) or "OK")
    except Exception as e:  # noqa: BLE001
        print(r["id"], "ERROR:", type(e).__name__, str(e)[:300])
