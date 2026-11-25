"""Propose Reflexion lessons from DEV results only.   python scripts/reflect.py evals/results/c2_team_dev_run1.json
Proposals are written as status=proposed; nothing is used until a person approves it with scripts/review_lessons.py."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from analyst_desk.llm import LLM
from analyst_desk.reflexion import LessonStore, propose_lessons

if __name__ == "__main__":
    for p in sys.argv[1:]:
        if "heldout" in Path(p).name:
            sys.exit(f"refusing {p}: lessons are learned from dev results only")
        rows = json.load(open(p))["rows"]
        new = propose_lessons(rows, LLM(budget_tokens=10**9), LessonStore())
        print(f"{p}: {len(new)} new proposals")
        for les in new:
            print(f"  {les.id} (from {les.source_case}): {les.text}")
