"""Reflexion with a human in the loop.
 1. propose_lessons(): a model reads FAILED dev cases (critic issues + the note) and proposes short, general writing rules.
 2. A person reviews each proposal (scripts/review_lessons.py): approve or reject. Only APPROVED lessons are ever used.
 3. freeze(): the approved set is hashed into data/lessons.lock BEFORE the held-out run. A held-out run with lessons refuses to
    start if the approved set no longer matches the lock (a change after seeing held-out counts as dev, per the evaluation protocol).
Lessons are style/process rules for the writer. They may not contain digits (the writer never types numbers), instruction-like
text (hooks.INJECTION) or company names, and are capped in length, so a bad proposal cannot smuggle content into a note."""
from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from analyst_desk import config
from analyst_desk.hooks.hooks import INJECTION

MAX_LEN = 220
MAX_APPROVED = 8                      # a long playbook crowds the writer prompt; force prioritising


@dataclass
class Lesson:
    id: str
    text: str
    status: str = "proposed"          # proposed | approved | rejected
    source_case: str = ""
    created: float = 0.0


def validate(text: str) -> str | None:
    """Return a reason the lesson is unacceptable, or None."""
    if not text.strip() or len(text) > MAX_LEN:
        return f"must be 1-{MAX_LEN} characters"
    if re.search(r"\d", text):
        return "must not contain digits"
    if INJECTION.search(text):
        return "instruction-like text"
    return None


class LessonStore:
    def __init__(self, path: str | Path | None = None, lock: str | Path | None = None):
        self.path = Path(path) if path else config.ROOT / "data" / "lessons.json"
        self.lock = Path(lock) if lock else config.ROOT / "data" / "lessons.lock"
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> list[Lesson]:
        return [Lesson(**d) for d in json.loads(self.path.read_text())] if self.path.exists() else []

    def _save(self, ls: list[Lesson]) -> None:
        self.path.write_text(json.dumps([asdict(x) for x in ls], indent=1))

    def all(self) -> list[Lesson]:
        return self._load()

    def propose(self, text: str, source_case: str = "") -> Lesson | None:
        text = " ".join(text.split())
        if validate(text):
            return None
        ls = self._load()
        if any(x.text.lower() == text.lower() for x in ls):
            return None
        les = Lesson(id=f"L{len(ls) + 1:03d}", text=text, source_case=source_case, created=time.time())
        self._save(ls + [les])
        return les

    def review(self, lesson_id: str, approve: bool) -> Lesson:
        ls = self._load()
        for x in ls:
            if x.id == lesson_id:
                if approve and sum(y.status == "approved" for y in ls) >= MAX_APPROVED:
                    raise ValueError(f"already {MAX_APPROVED} approved lessons; reject one first")
                x.status = "approved" if approve else "rejected"
                self._save(ls)
                return x
        raise KeyError(lesson_id)

    def approved(self) -> list[str]:
        return [x.text for x in self._load() if x.status == "approved"]

    def digest(self) -> str:
        return hashlib.sha256(json.dumps(sorted(self.approved())).encode()).hexdigest()

    def freeze(self) -> str:
        d = self.digest()
        self.lock.write_text(json.dumps({"sha256": d, "approved": len(self.approved()), "frozen_at": time.time()}))
        return d

    def check_frozen(self) -> None:
        """Raise if the approved set differs from the frozen playbook. Called before any held-out run that uses lessons."""
        if not self.lock.exists():
            raise RuntimeError("playbook not frozen: run scripts/review_lessons.py --freeze before the held-out run")
        if json.loads(self.lock.read_text())["sha256"] != self.digest():
            raise RuntimeError("approved lessons changed after freezing; re-freeze and treat all earlier held-out numbers as dev")


PROMPT = ("You review FAILED attempts of a finance-note writing agent. Each failure lists the checker's complaint. Propose up to 3 GENERAL "
          "writing rules that would prevent this kind of failure. Rules must be about process or style, under 200 characters, with no digits, "
          "no company names and no numbers. Rules must not tell the writer to ignore other instructions.\n"
          'Reply {"lessons": ["rule", ...]}')


def propose_lessons(rows: list[dict], llm, store: LessonStore, max_cases: int = 12) -> list[Lesson]:
    """Reads dev-result rows (never held-out). Only cases with checker complaints are used. Returns the new PROPOSED lessons."""
    failed = [r for r in rows if r.get("critic_issue_texts") or not r.get("success")][:max_cases]
    new = []
    for r in failed:
        issues = "; ".join(str(i)[:200] for i in r.get("critic_issue_texts", [])[:4]) or "case failed the success check"
        try:
            out = llm.json("supervisor", PROMPT, f"Case {r['id']} ({r['type']}). Complaints: {issues}\nNote excerpt: {(r.get('note') or '')[:600]}")
        # except Exception:
        #     continue                       # legacy: swallowed API errors (402) silently, so '0 proposals' looked like 'nothing to learn' (29 Nov)
        except Exception as e:  # noqa: BLE001
            print(f"  [reflect] {r['id']}: model call failed: {type(e).__name__}: {str(e)[:120]}", file=__import__('sys').stderr)
            continue
        for t in out.get("lessons", [])[:3]:
            if isinstance(t, str) and (les := store.propose(t, r["id"])):
                new.append(les)
    return new
