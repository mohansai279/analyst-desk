"""Challenge A: deterministic number verification. Code, not an LLM, decides whether a number checks out."""
import math

from .state import Draft, Fact


def verify_numbers(draft: Draft, facts: dict[str, Fact]) -> list[str]:
    """Return a list of issues; empty list means every number is traceable and matches.

    Direct number: one fact_id, value must equal the fact value.
    Derived number: formula over named facts is not re-evaluated here yet (TODO: re-run in sandbox);
    for now require every cited fact to exist and units to be consistent.
    """
    issues = []
    for n in draft["numbers"]:
        if not n["fact_ids"]:
            issues.append(f"{n['label']}: no fact_id")
            continue
        missing = [f for f in n["fact_ids"] if f not in facts]
        if missing:
            issues.append(f"{n['label']}: unknown fact_id {missing}")
            continue
        if len(n["fact_ids"]) == 1 and not n.get("formula"):
            f = facts[n["fact_ids"][0]]
            if not math.isclose(n["value"], f["value"], rel_tol=1e-9):
                issues.append(f"{n['label']}: note says {n['value']} but fact {f['fact_id']} is {f['value']}")
        else:
            units = {facts[i]["unit"] for i in n["fact_ids"]}
            if len(units) > 1:
                issues.append(f"{n['label']}: mixed units {sorted(units)}")
            issues += _recompute_ratio(n, facts)
    return issues


def _recompute_ratio(n, facts) -> list[str]:
    """For formulas of the form 'ConceptA/ConceptB': find those facts by concept (3rd part of fact_id), divide, compare."""
    f = n.get("formula") or ""
    if f.count("/") != 1:
        return []
    a, b = (x.strip() for x in f.split("/"))
    by_concept = {i.split(":")[2]: facts[i] for i in n["fact_ids"] if i.count(":") >= 4}
    if a not in by_concept or b not in by_concept:
        return [f"{n['label']}: formula {f!r} does not match its cited facts"]
    fa, fb = by_concept[a], by_concept[b]
    if fa["period_end"] != fb["period_end"]:
        return [f"{n['label']}: numerator and denominator are from different periods"]
    if fb["value"] == 0 or not math.isclose(n["value"], fa["value"] / fb["value"], rel_tol=1e-6):
        return [f"{n['label']}: stated {n['value']} but {f} from the cited facts is {fa['value'] / fb['value']:.6f}"]
    return []
