"""Query-side analysis: pull company / fiscal-year / item filters out of a natural-language question."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

_SUFFIX = re.compile(r"\b(inc|corp|corporation|co|company|ltd|plc|holdings|group|incorporated|the|/de/|/new/|n\.v\.|&)\b\.?", re.I)

ITEM_HINTS = [  # (regex, item key)
    (r"risk factors?|biggest risks?|key risks?", "1A"),
    (r"legal proceedings?|litigation", "3"),
    (r"management'?s discussion|md&a|liquidity", "7"),
    (r"market risk", "7A"),
]


def _alias(title: str) -> str:
    t = re.sub(r"[.,]", "", title.lower())
    t = re.sub(r"\s*/[a-z]{2,3}\b/?", " ", t)          # state-of-incorporation tails like "/DE", "/NEW"
    t = _SUFFIX.sub(" ", t)
    return re.sub(r"\s+", " ", t).strip()


# metric phrase -> the vocabulary financial statements actually use (query expansion)
METRIC_EXPANSIONS = [
    (r"revenue|sales", "net sales total revenues revenue consolidated statements of operations income"),
    (r"net income|net earnings|profit", "net income net earnings consolidated statements of operations income"),
    (r"operating income|operating profit", "operating income income from operations consolidated statements of operations"),
    (r"total assets|balance sheet", "total assets total liabilities consolidated balance sheets"),
    (r"equity", "total stockholders equity shareholders equity consolidated balance sheets"),
    (r"operating activities|cash flow", "net cash provided by operating activities consolidated statements of cash flows"),
    (r"research and development|r&d", "research and development expense operating expenses"),
]
METRIC_INTENT = re.compile(r"\b(what was|how much|how many|total|amount of|reported)\b", re.I)


@dataclass
class Analysis:
    companies: list[str] = field(default_factory=list)
    years: list[int] = field(default_factory=list)
    items: list[str] = field(default_factory=list)
    expansion: str = ""
    metric: bool = False      # question asks for a reported figure -> prefer table passages


class QueryAnalyzer:
    def __init__(self, tickers: list[str], tickers_json: Path):
        data = json.loads(Path(tickers_json).read_text())
        by_t = {v["ticker"].upper(): v["title"] for v in data.values()}
        self.aliases: dict[str, str] = {}
        for t in tickers:
            title = by_t.get(t.upper())
            if title:
                a = _alias(title)
                if len(a) >= 3:
                    self.aliases[a] = t.upper()
        # first word of a multi-word name ("Qualcomm", "Salesforce"), when it is unambiguous and not generic
        generic = {"american", "first", "united", "national", "bank", "general", "global", "international", "advanced", "applied", "texas",
                   "morgan", "wells", "charles", "capital", "the", "new", "pnc", "us"}
        firsts: dict[str, list[str]] = {}
        for a, t in list(self.aliases.items()):
            w = a.split()[0]
            if len(a.split()) > 1 and len(w) >= 4 and w not in generic:
                firsts.setdefault(w, []).append(t)
        for w, ts in firsts.items():
            if len(set(ts)) == 1 and w not in self.aliases:
                self.aliases[w] = ts[0]
        # short common spoken names
        self.aliases.update({"google": "GOOGL", "alphabet": "GOOGL", "facebook": "META", "bank of america": "BAC",
                             "jpmorgan": "JPM", "jp morgan": "JPM", "goldman sachs": "GS", "morgan stanley": "MS",
                             "wells fargo": "WFC", "american express": "AXP", "citigroup": "C", "citi": "C", "us bancorp": "USB", "capital one": "COF", "bny mellon": "BNY"})
        self.aliases = {a: t for a, t in self.aliases.items() if t in {x.upper() for x in tickers}}
        self.tickers = {t.upper() for t in tickers}

    def analyze(self, q: str) -> Analysis:
        low = " " + re.sub(r"[.,]", "", q.lower()) + " "
        found: list[str] = []
        for a in sorted(self.aliases, key=len, reverse=True):          # longest alias first
            if re.search(rf"(?<![a-z]){re.escape(a)}(?![a-z])", low) and self.aliases[a] not in found:
                found.append(self.aliases[a])
                low = low.replace(a, " ")                              # don't double-match substrings
        for tok in re.findall(r"\b[A-Z]{1,5}\b", q):                   # explicit tickers like "AAPL"
            if tok in self.tickers and tok not in found and tok not in {"A", "C", "V", "MA", "IT", "ALL"} | ({"C", "V"} - set()):
                found.append(tok)
        years = sorted({int(y) for y in re.findall(r"\b(20[0-3]\d)\b", q)})
        items = [it for rx, it in ITEM_HINTS if re.search(rx, q, re.I)]
        exp = " ".join(e for rx, e in METRIC_EXPANSIONS if re.search(rx, q, re.I))
        return Analysis(found, years, items, exp, bool(exp) and bool(METRIC_INTENT.search(q)))


_DEFAULT: list = [None]


def default_analyzer() -> "QueryAnalyzer":
    """Shared analyzer over the configured companies (built once)."""
    if _DEFAULT[0] is None:
        from analyst_desk import config
        tickers = [t for g in config.load()["companies"].values() for t in g]
        _DEFAULT[0] = QueryAnalyzer(tickers, config.ROOT / "data/edgar_cache/company_tickers.json")
    return _DEFAULT[0]
