"""Typed graph state and the typed hand-off objects between agents."""
import operator
from typing import Annotated, Literal, TypedDict


class Fact(TypedDict):
    fact_id: str          # "<cik10>:<taxonomy>:<concept>:<period_end>:<accession>"
    value: float
    unit: str
    period_end: str


class NumberClaim(TypedDict):
    label: str            # e.g. "MSFT operating margin FY2024"
    value: float
    fact_ids: list[str]   # derived numbers cite every input fact
    formula: str | None   # e.g. "operating_income / revenue"


class Draft(TypedDict):
    text: str
    numbers: list[NumberClaim]
    passage_ids: list[str]


class Plan(TypedDict):
    sub_questions: list[str]
    outline: list[str]
    companies: list[str]


class State(TypedDict, total=False):
    request: str
    analyst: str                                      # who is asking; selects memory (prefs, coverage, watchlist)
    prefs: dict                                       # loaded from memory, style only
    plan: Plan
    findings: Annotated[list[dict], operator.add]     # parallel researchers append
    facts: dict[str, Fact]                            # fact_id -> Fact
    risk_diff: list[dict]
    draft: Draft
    all_numbers: list[NumberClaim]                    # every computed figure from quant; the writer must use all of them
    critic_issues: list[str]
    revisions: int
    approved_hash: str
    status: Literal["planning", "researching", "drafting", "awaiting_approval", "published", "rejected", "blocked"]
    tokens_used: int
