"""Records the human approval decision for the proposed lessons (30 Nov 2026).
Approved on the owner's chat reply ("do what is correct") to the exact list and recommendation; the selection was proposed by the assistant.
   python scripts/approve_lessons.py"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from analyst_desk.reflexion import LessonStore
APPROVE = {"L007", "L009", "L014", "L017", "L018", "L026", "L027", "L031", "L032", "L033"}
st = LessonStore()
for x in [y for y in st.all() if y.status == "proposed"]:
    st.review(x.id, x.id in APPROVE)
for x in st.all():
    print(x.id, x.status)
print("approved:", len(st.approved()))
