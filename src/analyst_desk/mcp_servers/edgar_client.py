"""Cached, rate-limited SEC EDGAR client. Pure Python so it can be unit-tested without MCP or network.

Rules from the brief: identify via User-Agent, stay below 10 req/s, cache everything locally.
"""
from __future__ import annotations

import json
import threading
import time
from datetime import date
from pathlib import Path
from typing import Callable

import httpx

from analyst_desk import config

_lock = threading.Lock()
_last_call = 0.0
STATS = {"cache_hits": 0, "network_calls": 0}  # feeds the cache-hit metric on the dashboard


def _default_fetch(url: str) -> dict:
    cfg = config.load()["edgar"]
    global _last_call
    with _lock:  # simple global rate limiter
        wait = 1.0 / cfg["max_rps"] - (time.monotonic() - _last_call)
        if wait > 0:
            time.sleep(wait)
        _last_call = time.monotonic()
    r = httpx.get(url, headers={"User-Agent": cfg["user_agent"]}, timeout=30, follow_redirects=True)
    r.raise_for_status()
    return r.json()


def _default_fetch_text(url: str) -> str:
    cfg = config.load()["edgar"]
    global _last_call
    with _lock:
        wait = 1.0 / cfg["max_rps"] - (time.monotonic() - _last_call)
        if wait > 0:
            time.sleep(wait)
        _last_call = time.monotonic()
    r = httpx.get(url, headers={"User-Agent": cfg["user_agent"]}, timeout=60, follow_redirects=True)
    r.raise_for_status()
    return r.text


class EdgarClient:
    def __init__(self, cache_dir: str | Path | None = None, fetch: Callable[[str], dict] | None = None):
        cfg = config.load()["edgar"]
        self.cache_dir = Path(cache_dir or config.ROOT / cfg["cache_dir"])
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._fetch = fetch or _default_fetch

    def _cached(self, name: str, url: str) -> dict:
        path = self.cache_dir / name
        if path.exists():
            STATS["cache_hits"] += 1
            return json.loads(path.read_text())
        STATS["network_calls"] += 1
        data = self._fetch(url)
        path.write_text(json.dumps(data))
        return data

    def fiscal_year(self, cik: int | str, period_end: str) -> int | None:
        """The company's own fiscal-year label for a 10-K period (SEC 'fy' of the ORIGINAL filing), or None if unknown.

        Scans every concept and takes the globally earliest-filed 10-K row for that period end; a later filing that merely repeats
        the period as a comparative must not win. Needed because conventions differ: NVDA/CRM/DELL name a year ending Jan-2025
        'fiscal 2025', others use the start year. Caveat: the SEC label itself can be inconsistent (CRM tags two consecutive years
        as 2025), so callers must still guard against duplicate years per company.
        """
        key = self.pad(cik)
        cache = self.__dict__.setdefault("_fy_cache", {})
        if key not in cache:
            first: dict[str, tuple[str, int]] = {}
            for concepts in self.companyfacts(cik)["facts"].values():
                for c in concepts.values():
                    for rows in c["units"].values():
                        for r in rows:
                            if r.get("form") == "10-K" and r.get("fp") == "FY" and r.get("fy") and r.get("end"):
                                cur = first.get(r["end"])
                                if cur is None or r["filed"] < cur[0]:
                                    first[r["end"]] = (r["filed"], int(r["fy"]))
            cache[key] = {end: fy for end, (_, fy) in first.items()}
        return cache[key].get(period_end)

    def ticker_map(self) -> dict[str, int]:
        """ticker -> CIK from SEC's own list (cached). Raises KeyError via caller if a ticker is unknown."""
        data = self._cached("company_tickers.json", "https://www.sec.gov/files/company_tickers.json")
        return {v["ticker"].upper(): int(v["cik_str"]) for v in data.values()}

    def resolve(self, tickers: list[str]) -> tuple[dict[str, int], list[str]]:
        m = self.ticker_map()
        found = {t: m[t.upper()] for t in tickers if t.upper() in m}
        return found, [t for t in tickers if t.upper() not in m]

    def filing_html(self, url: str, name: str, fetch_text: Callable[[str], str] | None = None) -> Path:
        """Download a filing's primary HTML once; later calls hit the local copy."""
        d = self.cache_dir.parent / "filings"
        d.mkdir(parents=True, exist_ok=True)
        path = d / name
        if path.exists():
            STATS["cache_hits"] += 1
            return path
        STATS["network_calls"] += 1
        path.write_text((fetch_text or _default_fetch_text)(url), encoding="utf-8")
        return path

    @staticmethod
    def pad(cik: int | str) -> str:
        return f"{int(cik):010d}"

    def submissions(self, cik: int | str) -> dict:
        c = self.pad(cik)
        return self._cached(f"submissions_{c}.json", f"https://data.sec.gov/submissions/CIK{c}.json")

    def companyfacts(self, cik: int | str) -> dict:
        c = self.pad(cik)
        return self._cached(f"companyfacts_{c}.json", f"https://data.sec.gov/api/xbrl/companyfacts/CIK{c}.json")

    def list_10k(self, cik: int | str, at_least: int = 3) -> list[dict]:
        """10-K filings, newest first.

        EDGAR's 'recent' block holds only the latest ~1000+ filings; heavy filers (banks issue thousands of notes) can show a
        single 10-K there. For the rest we use the 10-K filing dates already in companyfacts and fetch ONLY the older-filings
        pages whose date range covers those dates (1 page per missing year, not a walk through 70 pages).
        """
        sub = self.submissions(cik)
        out: list[dict] = []
        seen: set[str] = set()

        def collect(block: dict) -> None:
            for i, form in enumerate(block["form"]):
                acc = block["accessionNumber"][i]
                if form == "10-K" and acc not in seen:
                    seen.add(acc)
                    out.append({
                        "accession": acc,
                        "filing_date": block["filingDate"][i],
                        "report_date": block["reportDate"][i],  # fiscal period end
                        "primary_document": block["primaryDocument"][i],
                        "url": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{block['primaryDocument'][i]}",
                    })

        collect(sub["filings"]["recent"])
        pages = sub["filings"].get("files", [])
        if len(out) < at_least and pages:
            filed = set()
            for concepts in self.companyfacts(cik)["facts"].values():
                for c in concepts.values():
                    for rows in c["units"].values():
                        filed.update((r["accn"], r["filed"]) for r in rows if r.get("form") == "10-K")
                if len(filed) >= at_least + 2:
                    break
            fetched: set[str] = set()
            for accn, date in sorted(filed, key=lambda t: t[1], reverse=True):
                if len(out) >= at_least:
                    break
                if accn in seen:
                    continue
                for f in pages:
                    if f["filingFrom"] <= date <= f["filingTo"] and f["name"] not in fetched:
                        fetched.add(f["name"])
                        collect(self._cached(f["name"], f"https://data.sec.gov/submissions/{f['name']}"))
                        break
        return sorted(out, key=lambda r: r["report_date"], reverse=True)

    def annual_facts(self, cik: int | str, concept: str, taxonomy: str = "us-gaap", unit: str = "USD") -> list[dict]:
        """Annual (about 12-month duration) 10-K values, one per period end, latest filing wins.

        Keyed by period end date, NOT by the 'fy' field: in companyfacts 'fy' is the filing's fiscal year,
        so prior-year comparatives carry the same fy. Aligning fiscal years is the quant agent's job.
        """
        facts = self.companyfacts(cik)["facts"].get(taxonomy, {}).get(concept)
        if not facts:
            return []
        by_end: dict[str, dict] = {}
        first_filed: dict[str, dict] = {}   # earliest 10-K per period end = the original filing; its 'fy' is the company's own fiscal-year label
        for f in facts["units"].get(unit, []):
            if f.get("form") != "10-K" or "start" not in f:
                continue
            days = (date.fromisoformat(f["end"]) - date.fromisoformat(f["start"])).days
            if not 350 <= days <= 380:
                continue
            prev = by_end.get(f["end"])
            if prev is None or f["filed"] > prev["filed"]:
                by_end[f["end"]] = f
            ff = first_filed.get(f["end"])
            if ff is None or f["filed"] < ff["filed"]:
                first_filed[f["end"]] = f
        cik10 = self.pad(cik)
        return [
            {
                # The fact ID: every number in a note must carry one.
                "fact_id": f"{cik10}:{taxonomy}:{concept}:{f['end']}:{f['accn']}",
                "concept": concept, "unit": unit, "value": f["val"],
                "period_start": f["start"], "period_end": f["end"],
                "accession": f["accn"], "filed": f["filed"],
                "fiscal_year": first_filed[f["end"]].get("fy"),   # SEC DocumentFiscalYearFocus of the original 10-K
            }
            for _, f in sorted(by_end.items())
        ]
