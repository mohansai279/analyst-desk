"""'What changed since our last note?' Computed by code from the NumberClaims of the last published note and the new draft.
No model writes this section, and no number in it is typed by hand: every figure is a stored or freshly computed claim."""
from __future__ import annotations

import datetime as dt


def _fmt(n: dict) -> str:
    from analyst_desk.agents.team import fmt_value
    return fmt_value(n)


def changes_since(prev_numbers: list[dict], new_numbers: list[dict]) -> list[dict]:
    """Per label: 'new' (not in the last note), 'restated' (same label, different value), or unchanged (omitted)."""
    old = {n["label"]: n for n in prev_numbers}
    out = []
    for n in new_numbers:
        if n["label"] not in old:
            out.append({"label": n["label"], "kind": "new", "new": n})
        elif abs(old[n["label"]]["value"] - n["value"]) > 1e-9 * max(1.0, abs(n["value"])):
            out.append({"label": n["label"], "kind": "restated", "old": old[n["label"]], "new": n})
    return out


def render_changes_section(changes: list[dict], prev_created: float | None) -> str:
    when = dt.datetime.fromtimestamp(prev_created, dt.timezone.utc).strftime("%Y-%m-%d") if prev_created else "the previous note"
    head = f"Changes since the last note ({when})"
    if not changes:
        return f"{head}\n- No figure differs from the last note."
    lines = []
    for c in changes:
        if c["kind"] == "new":
            lines.append(f"- {c['label']}: new this time, {_fmt(c['new'])}.")
        else:
            lines.append(f"- {c['label']}: was {_fmt(c['old'])}, now {_fmt(c['new'])}.")
    return head + "\n" + "\n".join(lines)
