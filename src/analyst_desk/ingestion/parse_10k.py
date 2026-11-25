"""10-K HTML -> passages. Split by Item, keep tables as tables, attach company / fiscal year / item metadata.

Design notes (learned from real filings):
- The Table of Contents also contains 'Item 1A'. For each Item we take the heading occurrence with the LONGEST span to the
  next heading, which skips the TOC entries.
- Tables are rendered as pipe-separated rows and stored as their own passages (kind='table') so numbers stay in rows/columns.
- Hidden inline-XBRL header blocks (ix:header) are removed; they are machine data, not reading text.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import warnings

from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

from analyst_desk.agents.quant import fiscal_label

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)  # iXBRL files are XHTML; lxml HTML mode is fine

ITEM_RE = re.compile(r"^\s*(?:PART\s+[IV]+\s*[,.\-–—:]?\s*)?ITEM\s*(\d{1,2}(?:\s*\(?[ABC]\)?)?)\s*[.:\-–—]?\s*(.{0,120})$", re.I)


def _item_key(m: re.Match) -> str:
    return re.sub(r"[\s()]", "", m.group(1)).upper()   # 'ITEM 1(A)' -> '1A' 
MAX_CHARS = 1800        # text chunk size (about 400 tokens)
MIN_TABLE_CELLS = 4     # smaller tables are layout, not data
MAX_TABLE_ROWS = 60


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("\xa0", " ")).strip()


FOOTER_RE = re.compile(r"^(?:.{0,60}Form\s+10-K\s*\|?\s*\d{1,3}|\d{1,3}|Table of Contents|Index)$", re.I)
MIN_TEXT_CHARS = 30


def _layout_lines(t) -> list[str]:
    """Text of a table that is not data (headings, boxed paragraphs). Headings such as 'Item 1A' often live in these."""
    out = []
    for tr in t.find_all("tr"):
        line = _clean(" ".join(td.get_text(" ") for td in tr.find_all(["td", "th"])))
        if line:
            out.append(line)
    return out


def _table_to_text(t) -> str | None:
    rows = []
    cells_total = 0
    for tr in t.find_all("tr"):
        cells = [_clean(td.get_text(" ")) for td in tr.find_all(["td", "th"])]
        cells = [c for c in cells if c and c not in ("$", ")", "%", "(")]
        if cells:
            cells_total += len(cells)
            rows.append(" | ".join(cells))
    if cells_total < MIN_TABLE_CELLS or len(rows) < 2:
        return None
    return "\n".join(rows[:MAX_TABLE_ROWS])


def html_to_lines(html: str) -> list[tuple[str, str]]:
    """Return [(kind, text)] in document order; kind is 'text' or 'table'."""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup.find_all(["ix:header", "script", "style"]):
        tag.decompose()
    out: list[tuple[str, str]] = []
    # replace each table by a marker element, then walk text
    tables: list = []   # entry: data-table text, or list[str] of layout lines
    for t in soup.find_all("table"):
        tt = _table_to_text(t)
        tables.append(tt if tt is not None else _layout_lines(t))
        marker = soup.new_string(f"\n@@TABLE{len(tables) - 1}@@\n")
        t.replace_with(marker)
    text = soup.get_text("\n")
    for line in text.split("\n"):
        line = _clean(line)
        if not line:
            continue
        m = re.fullmatch(r"@@TABLE(\d+)@@", line)
        if m:
            tt = tables[int(m.group(1))]
            if isinstance(tt, list):
                out.extend(("text", x) for x in tt if not FOOTER_RE.match(x))
            elif tt:
                out.append(("table", tt))
        elif not FOOTER_RE.match(line):
            out.append(("text", line))
    return out


def split_items(lines: list[tuple[str, str]]) -> dict[str, list[tuple[str, str]]]:
    """Assign every line to the Item it falls under, walking the document in order.

    - A heading for the item we are already in is ignored (running page headers such as 'PART II Item 7' repeat on every page).
    - Text before the first heading goes to item 'PRE'.
    - Table-of-contents entries make tiny spans for each item; they are dropped when the same item has a real (longer) span.
    """
    spans: list[tuple[str, int, int]] = []   # (item, start, end)
    cur, start = "PRE", 0
    for i, (kind, text) in enumerate(lines):
        if kind == "text" and len(text) < 140:
            m = ITEM_RE.match(text)
            if m and _item_key(m) != cur:
                spans.append((cur, start, i))
                cur, start = _item_key(m), i
    spans.append((cur, start, len(lines)))

    size = lambda sp: sum(len(t) for _, t in lines[sp[1]:sp[2]])
    by_item: dict[str, list] = {}
    for sp in spans:
        by_item.setdefault(sp[0], []).append(sp)
    out: dict[str, list[tuple[str, str]]] = {}
    for item, sps in by_item.items():
        keep = [sp for sp in sps if size(sp) >= 300] or [max(sps, key=size)]
        out[item] = [ln for sp in keep for ln in lines[sp[1]:sp[2]]]
    return out


def chunk(lines: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Group consecutive text lines up to MAX_CHARS; every table is its own passage."""
    out, buf = [], ""
    expanded: list[tuple[str, str]] = []
    for kind, text in lines:
        if kind == "text" and len(text) > MAX_CHARS:
            expanded += [("text", part) for part in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text)]
        else:
            expanded.append((kind, text))
    for kind, text in expanded:
        if kind == "table":
            if buf:
                out.append(("text", buf)); buf = ""
            out.append(("table", text))
        elif len(buf) + len(text) + 1 > MAX_CHARS and buf:
            out.append(("text", buf)); buf = text
        else:
            buf = f"{buf} {text}".strip()
    if buf:
        out.append(("text", buf))
    return [(k, t) for k, t in out if k == "table" or len(t) >= MIN_TEXT_CHARS or ITEM_RE.match(t)]


def parse_filing(path: Path, ticker: str, report_date: str, fiscal_year: int | None = None) -> list[dict]:
    html = path.read_text(encoding="utf-8", errors="ignore")
    items = split_items(html_to_lines(html))
    if not ({"1A", "7"} & items.keys()) and "PRE" in items:
        # Topic-organised filings (some banks, Intel) have no 'Item N' headings: the item is unknown, say so explicitly.
        items["NA"] = items.pop("PRE")
    year = fiscal_year or fiscal_label(report_date)   # IDs use the period-end date (always unique per filing); `year` is the fiscal-year label, SEC focus when known (see EdgarClient.fiscal_year)
    passages, n = [], 0
    for item, lines in sorted(items.items()):
        for kind, text in chunk(lines):
            n += 1
            passages.append({"passage_id": f"{ticker}-{report_date}-{item}-{n:04d}", "company": ticker, "year": year,
                             "period_end": report_date, "item": item, "kind": kind, "text": text})
    return passages


def write_jsonl(passages: list[dict], out: Path, append: bool = False) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "a" if append else "w", encoding="utf-8") as f:
        for p in passages:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
