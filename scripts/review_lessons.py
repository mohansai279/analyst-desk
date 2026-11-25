"""Human review of Reflexion lessons.
   python scripts/review_lessons.py              interactive: approve / reject each proposed lesson
   python scripts/review_lessons.py --list       show all lessons with status
   python scripts/review_lessons.py --freeze     freeze the approved set before the held-out run"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from analyst_desk.reflexion import LessonStore

if __name__ == "__main__":
    st = LessonStore()
    if "--freeze" in sys.argv:
        print("frozen:", st.freeze(), f"({len(st.approved())} approved lessons)")
    elif "--list" in sys.argv:
        for x in st.all():
            print(f"{x.id} [{x.status:8s}] (from {x.source_case}) {x.text}")
    else:
        for x in [y for y in st.all() if y.status == "proposed"]:
            ans = input(f"{x.id} (from {x.source_case}): {x.text}\n  approve? [y/n/skip] ").strip().lower()
            if ans in ("y", "n"):
                st.review(x.id, ans == "y")
