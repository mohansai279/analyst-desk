"""Pull EDGAR data for the whole company universe in config: submissions + companyfacts JSON, and the last N 10-K HTMLs.

Everything is cached under data/. Safe to re-run: cached items are skipped (no repeat network calls).
Usage:
  python scripts/pull_edgar.py --limit 5 --no-html   # smoke run: 5 per sector, facts only (~1 min)
  python scripts/pull_edgar.py --no-html             # all companies, facts only
  python scripts/pull_edgar.py                       # all companies + 10-K HTML (hundreds of MB; ~10-20 min)
  python scripts/pull_edgar.py MSFT GOOGL            # just these tickers
"""
import sys

from analyst_desk import config
from analyst_desk.mcp_servers.edgar_client import STATS, EdgarClient


def main(argv: list[str]) -> int:
    cfg = config.load()
    want_html = "--no-html" not in argv
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else None
    only = {a.upper() for a in argv if a[:1].isalpha() and not a.startswith("--") and not a.isdigit()}
    client = EdgarClient()
    n = cfg["filings_per_company"]
    failures = 0
    for sector, tickers in cfg["companies"].items():
        tickers = [t for t in tickers if not only or t in only][:limit]
        ciks, missing = client.resolve(tickers)
        for t in missing:
            failures += 1
            print(f"[{sector}] {t:5} NOT FOUND in SEC ticker list")
        for ticker, cik in ciks.items():
            try:
                name = client.submissions(cik)["name"]
                client.companyfacts(cik)
                filings = client.list_10k(cik, at_least=n)[:n]
                print(f"[{sector}] {ticker:5} {name} | 10-Ks: {[f['report_date'] for f in filings]}")
                if want_html:
                    for f in filings:
                        client.filing_html(f["url"], f"{ticker}_{f['report_date']}.html")
            except Exception as e:  # keep going; report at the end
                failures += 1
                print(f"[{sector}] {ticker:5} FAILED: {type(e).__name__}: {e}")
    print(f"done. network calls: {STATS['network_calls']}, cache hits: {STATS['cache_hits']}, failures: {failures}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
