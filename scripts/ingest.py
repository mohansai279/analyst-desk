"""Parse every downloaded 10-K in data/filings/ into data/passages.jsonl (Item-split, tables kept as tables).

Usage:  python scripts/ingest.py            (all filings)
        python scripts/ingest.py MSFT JPM   (only these tickers)
Prints a per-file summary and flags files where no Item 1A (Risk Factors) was found.
"""
import sys
from pathlib import Path

from analyst_desk import config
from analyst_desk.ingestion.parse_10k import parse_filing, write_jsonl
from analyst_desk.mcp_servers.edgar_client import EdgarClient


def main(argv: list[str]) -> int:
    only = {a.upper() for a in argv}
    src = config.ROOT / "data" / "filings"
    out = config.ROOT / "data" / "passages.jsonl"
    files = sorted(p for p in src.glob("*.html") if not only or p.stem.split("_")[0] in only)
    if not files:
        print(f"no filings in {src}; run pull_data_full.bat first")
        return 1
    client = EdgarClient()
    tickers = {t for ts in config.load()["companies"].values() for t in ts}
    ciks, _ = client.resolve(sorted(tickers))
    out.unlink(missing_ok=True)
    # Fiscal-year labels: SEC's own focus year; if a company ends up with duplicate years (SEC tagging quirk, e.g. CRM), fall back to
    # the calendar year of the period end for ALL of that company's filings so (company, year) stays unique.
    years: dict[tuple[str, str], int | None] = {}
    for p in files:
        t, rd = p.stem.split("_", 1)
        years[(t, rd)] = client.fiscal_year(ciks[t], rd) if t in ciks else None
    for t in {k[0] for k in years}:
        mine = {k: v for k, v in years.items() if k[0] == t}
        vals = list(mine.values())
        if None in vals or len(set(vals)) != len(vals):
            print(f"note: {t} fiscal years from SEC are missing/duplicated {sorted(map(str, vals))}; using period-end year instead")
            for k in mine:
                years[k] = int(k[1][:4])
    total, flagged = 0, []
    for p in files:
        ticker, report_date = p.stem.split("_", 1)
        try:
            ps = parse_filing(p, ticker, report_date, years[(ticker, report_date)])
        except Exception as e:
            print(f"{p.name:32} FAILED {type(e).__name__}: {e}")
            flagged.append(p.name)
            continue
        write_jsonl(ps, out, append=True)
        total += len(ps)
        n1a = sum(1 for x in ps if x["item"] == "1A")
        tables = sum(1 for x in ps if x["kind"] == "table")
        warn = "" if n1a else "   <-- no Item 1A found"
        if not n1a:
            flagged.append(p.name)
        print(f"{p.name:32} {len(ps):5} passages  ({tables} tables, {n1a} in Item 1A){warn}")
    print(f"done. {len(files)} filings, {total} passages -> {out}. flagged: {len(flagged)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
