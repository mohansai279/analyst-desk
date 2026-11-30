"""Draws docs/img/architecture.svg (our own diagram, numbered to match docs/ARCHITECTURE.md walkthrough)."""
from pathlib import Path
W, H = 1100, 760
o = []
def box(x, y, w, h, title, sub="", fill="#eef3fb", stroke="#2b5fa8", num=None):
    o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>')
    o.append(f'<text x="{x+w/2}" y="{y+(20 if sub else h/2+5)}" text-anchor="middle" font-size="13" font-weight="700" fill="#16202f">{title}</text>')
    for i, line in enumerate(sub.split("\n") if sub else []):
        o.append(f'<text x="{x+w/2}" y="{y+37+i*14}" text-anchor="middle" font-size="11" fill="#445">{line}</text>')
    if num:
        o.append(f'<circle cx="{x+4}" cy="{y+4}" r="11" fill="#1d3557"/><text x="{x+4}" y="{y+8}" text-anchor="middle" font-size="12" font-weight="700" fill="#fff">{num}</text>')
def arrow(x1, y1, x2, y2, dash=False):
    d = ' stroke-dasharray="5 4"' if dash else ''
    o.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#555" stroke-width="1.4"{d} marker-end="url(#a)"/>')
CTRL = dict(fill="#fdecea", stroke="#c0392b"); DATA = dict(fill="#fbf3e4", stroke="#b7791f"); MCP = dict(fill="#e8f6f1", stroke="#1f8a70")
o.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="Segoe UI, Arial, sans-serif">')
o.append('<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="#555"/></marker></defs>')
o.append(f'<rect width="{W}" height="{H}" fill="#ffffff"/>')
o.append('<text x="20" y="28" font-size="18" font-weight="700" fill="#16202f">Analyst Desk: one request, top to bottom</text>')
o.append('<text x="20" y="46" font-size="11" fill="#667">Blue = agents and graph. Green = MCP servers. Amber = data. Red = control (guardrails, hooks, approval). Numbers match the walkthrough in docs/ARCHITECTURE.md.</text>')
box(30, 70, 150, 54, "Analyst", "asks, edits plan, signs note", **CTRL)
box(230, 70, 220, 54, "Web UI + FastAPI", "plan view, SSE stream, mode panel", num=1)
box(500, 70, 230, 54, "Input guard (guard_in)", "rules + model guard; text = data", num=1, **CTRL)
box(780, 70, 290, 54, "Output checks", "every number has a fact ID; no advice", **CTRL)
box(30, 160, 1040, 56, "Research lead + planner (LangGraph)", "typed state, plan edit interrupt, parallel fan-out, critic loop (max 2), token budget, SQLite checkpointer", num=2)
xs = [30, 235, 440, 645, 850]
for x, (t, s, n) in zip(xs, [("Researchers", "one per company\nparallel, cite passages", 3), ("Quant", "XBRL facts -> ratios\nin sandbox", 4), ("Risk-diff", "Item 1A this year\nvs last year", 5), ("Writer + critic", "placeholders; code fills\nnumbers; judge checks", 6), ("Memory", "preferences, watchlist\npast notes, lessons", 8)]):
    box(x, 250, 200, 62, t, s, num=n, **(DATA if t == "Memory" else {}))
box(30, 345, 1040, 36, "Hooks: pre-tool permission + token budget  |  post-tool trace  |  EDGAR rate limit", "", **CTRL)
for x, (t, s) in zip([30, 305, 580], [("filings-kb (read)", "hybrid search, rerank"), ("edgar (read)", "filings, XBRL facts, cached"), ("python-sandbox (read)", "no network, time limit")]):
    box(x, 415, 215, 56, t, s, **MCP)
box(855, 415, 215, 56, "Approval gate", "analyst signs hash of exact note", num=7, **CTRL)
box(855, 505, 215, 56, "research-portal (WRITE)", "publish_note, past notes (only write tool)", **CTRL)
box(855, 590, 215, 46, "Portal DB", "published notes", **DATA)
for x, (t, s) in zip([30, 305], [("Hybrid index", "10-K items + tables, BM25 + vectors"), ("EDGAR cache", "filings + companyfacts JSON")]):
    box(x, 505, 215, 50, t, s, **DATA)
box(30, 590, 215, 46, "Ingestion", "10-K HTML -> items, tables", **DATA)
o.append('<rect x="280" y="590" width="540" height="150" rx="8" fill="#f4f6f8" stroke="#aab" stroke-width="1"/>')
o.append('<text x="295" y="610" font-size="12" font-weight="700" fill="#16202f">Operate and measure</text>')
for x, (t, s) in zip([292, 424, 556, 688], [("Traces", "Prometheus\nGrafana"), ("Eval harness", "XBRL truth\nC0, C1, C2, C3"), ("Reflexion", "dev lessons\nhuman approves"), ("CI + Compose", "eval gate\n7 services")]):
    box(x, 625, 125, 80, t, s)
# arrows
arrow(180, 97, 230, 97); arrow(450, 97, 500, 97); arrow(615, 124, 615, 160); arrow(925, 160, 925, 124, True)
for x in xs: arrow(x + 100, 216, x + 100, 250)
arrow(550, 312, 550, 345); arrow(550, 381, 400, 415); arrow(550, 381, 690, 415); arrow(550, 381, 140, 415)
arrow(962, 381, 962, 415, True); arrow(962, 471, 962, 505); arrow(962, 561, 962, 590); arrow(137, 471, 137, 505); arrow(412, 471, 412, 505); arrow(137, 590, 137, 555)
o.append('</svg>')
Path("docs/img").mkdir(parents=True, exist_ok=True); Path("docs/img/architecture.svg").write_text("\n".join(o), encoding="utf-8")
print("ok")
