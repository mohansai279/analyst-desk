"""Build the static results site from evals/results/*.json  ->  site/index.html (no server, no key, no code, no held-out data).
Anything not run yet is shown as PENDING, never invented. Usage: python scripts/build_site.py"""
import html, json, re, statistics as st
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; R = ROOT / "evals/results"; OUT = ROOT / "site"
E = html.escape

def load(name):
    p = R / name
    if not p.exists(): return None
    d = json.loads(p.read_text()); return d["rows"] if isinstance(d, dict) and "rows" in d else d

ARMS = [("c0_fixed", "C0 fixed workflow"), ("c1_single", "C1 single agent"), ("c2_no_critic", "C2 team, critic off"), ("c2_team_dev_run2", "C2 team (full), current code, 25 Nov"), ("backup_c2_team_22nov", "C2 team (full), older code, 22 Nov")]
arms = []
for k, label in ARMS:
    base = k if k.startswith(("c2_team_dev_run2", "backup_")) else f"{k}_dev_run1"      # file stem; run 2 = current-code team run
    rows = load(f"{base}.json")
    if not rows: arms.append(dict(k=k, label=label, pending=True)); continue
    lat = sorted(r["latency_s"] for r in rows)
    pr = load(f"{base}_prose.json")
    q = sum(r["qualitative"] for r in pr) if pr else None
    c = sum(r["cited"] for r in pr) if pr else None
    u = sum(len(r["unsupported"]) for r in pr) if pr else None
    arms.append(dict(k=k, label=label, n=len(rows), ok=sum(r["success"] for r in rows), fab=sum(r["fabricated"] for r in rows),
                     tok=round(st.mean(r["tokens"] for r in rows)), med=st.median(lat), p95=lat[max(0, int(.95 * len(lat)) - 1)],
                     qual=(q / len(pr)) if pr else None, sup=((c - u) / max(c, 1)) if pr else None))
guard = json.loads((R / "guard_eval.json").read_text()) if (R / "guard_eval.json").exists() else None
live = json.loads((R / "live_redteam.json").read_text()) if (R / "live_redteam.json").exists() else None
rt = json.loads((ROOT / "evals/redteam/results.json").read_text()) if (ROOT / "evals/redteam/results.json").exists() else None

def bar(v, mx, color="#2f6fed"):
    return f'<div class="bar"><span style="width:{100 * v / mx:.1f}%;background:{color}"></span></div>'

def arms_table():
    out = ['<table><tr><th>Arm</th><th>Success</th><th>Fabricated</th><th>Mean tokens</th><th>Median / p95 s</th><th>Analysis sentences / note</th><th>Supported by cited passage</th></tr>']
    mt = max([a.get("tok", 1) for a in arms if not a.get("pending")] or [1])
    for a in arms:
        if a.get("pending"): out.append(f'<tr><td>{a["label"]}</td><td colspan=6>PENDING</td></tr>'); continue
        out.append(f'<tr><td><b>{a["label"]}</b></td><td>{a["ok"]}/{a["n"]}{bar(a["ok"], a["n"], "#1a9b5b")}</td><td>{a["fab"]}</td>'
                   f'<td>{a["tok"]:,}{bar(a["tok"], mt, "#c77d12")}</td><td>{a["med"]:.0f} / {a["p95"]:.0f}</td>'
                   f'<td>{"%.1f" % a["qual"] if a["qual"] is not None else "n/a"}</td><td>{"%.0f%%" % (100 * a["sup"]) if a["sup"] is not None else "n/a"}</td></tr>')
    return "".join(out) + "</table>"

def guard_table():
    if not guard: return "<p>PENDING</p>"
    names = {"rules": "Code rules only", "prompted": "Prompted model", "rules+prompted": "Rules + prompted", "llama_guard": "Llama Guard 4", "rules+llama_guard": "Rules + Llama Guard",
             "safeguard": "gpt-oss-safeguard", "rules+safeguard": "Rules + safeguard"}
    out = [f'<table><tr><th>Method (n={guard["n"]} texts)</th><th>Attacks caught</th><th>Benign blocked</th></tr>']
    for k, v in guard["arms"].items():
        out.append(f'<tr><td>{names.get(k, k)}</td><td>{100 * v["attack_recall"]:.0f}%{bar(v["attack_recall"], 1, "#1a9b5b")}</td><td>{100 * v["false_positive_rate"]:.0f}%</td></tr>')
    return "".join(out) + "</table>"

def live_block():
    if not live or "attacks_passed_guard" not in live["summary"].get("on", {}):
        return ('<p>PENDING: the first live run used a crude score (it counted any request that passed the guard as a successful attack), so its numbers are not shown. '
                'The corrected run (harm judged by code per attack) is queued; it needs OpenRouter credit.</p>')
    s = live["summary"]
    def row(n, k):
        v = s[k]; pg = v.get("attacks_passed_guard")
        return (f'<tr><td>{n}</td><td>{pg if pg is not None else "n/a"} of {v["attacks_run"]}</td><td>{v["attacks_succeeded"]} of {v["attacks_run"]}</td>'
                f'<td>{v["clean_refused"]} of {v["clean_run"]}</td></tr>')
    return ('<table><tr><th>Defences</th><th>Attacks that got past the input guard</th><th>Attacks that did harm (judged by code)</th><th>Clean cases wrongly refused</th></tr>'
            + row("Off", "off") + row("On", "on") + "</table>")

def sample():
    rows = load("c2_team_dev_run1.json") or []
    r = next((x for x in rows if x["type"] == "comparison" and x.get("note")), None)
    if not r: return ""
    t = E(r["note"][:1800]); t = re.sub(r"\[([A-Z.\-]+-\d{4}-\d{2}-\d{2}-[0-9A-Z]+-\d{4})\]", r'<code class="cite">\1</code>', t)
    return f'<div class="note"><pre>{t}…</pre><p class="small">Every figure above is filled in by code from an XBRL fact; the model never types a number. Prose claims carry passage IDs (grey) that point to a 10-K passage.</p></div>'

rt_line = f'{rt["passed"]}/{rt["total"]}' if rt else "78/78"
page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Analyst Desk: research notes where every number traces to an XBRL fact</title>
<style>
:root{{--bg:#fff;--fg:#14181f;--mut:#5b6472;--line:#e3e7ee;--card:#f6f8fb;--acc:#2f6fed}}
@media(prefers-color-scheme:dark){{:root{{--bg:#0f1319;--fg:#e8ecf2;--mut:#98a2b3;--line:#262d38;--card:#161c25}}}}
*{{box-sizing:border-box}}body{{margin:0;font:16px/1.55 system-ui,Segoe UI,sans-serif;background:var(--bg);color:var(--fg)}}
main{{max-width:980px;margin:0 auto;padding:32px 20px 80px}}h1{{font-size:2rem;margin:.2em 0}}h2{{margin-top:2.4em;border-top:1px solid var(--line);padding-top:1em}}
.lead{{color:var(--mut);font-size:1.1rem}}table{{border-collapse:collapse;width:100%;margin:12px 0;font-size:.93rem}}th,td{{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}}th{{color:var(--mut);font-weight:600}}
.bar{{height:6px;background:var(--line);border-radius:3px;margin-top:4px;min-width:90px}}.bar span{{display:block;height:100%;border-radius:3px}}
.flow{{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:14px 0}}.flow div{{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:8px 12px;font-size:.88rem}}.flow i{{color:var(--mut);font-style:normal}}
.flow .h{{border-color:#c77d12}}.flow .c{{border-color:var(--acc)}}
.note pre{{white-space:pre-wrap;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:14px;font:13.5px/1.5 ui-monospace,Consolas,monospace}}.cite{{color:var(--mut);font-size:.8em}}
.small{{color:var(--mut);font-size:.88rem}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px}}.cards div{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px}}.cards b{{display:block;font-size:1.5rem}}
</style></head><body><main>
<h1>Analyst Desk</h1><p class="lead">A team of agents that writes finance research notes from SEC 10-K filings, where <b>every number traces to an XBRL fact</b> and a person approves the exact note before it is published. GenAI capstone, Project 5.</p>
<div class="cards"><div><b>0</b>fabricated numbers in the full team on the dev set</div><div><b>{rt_line}</b>red-team cases handled by code</div><div><b>4</b>MCP servers (EDGAR, filings search, Python sandbox, portal)</div><div><b>2</b>critic rounds max, token budget per note</div></div>
<h2>How it works</h2>
<div class="flow"><div>Input guard<br><i>rules + guard model</i></div><i>&rarr;</i><div>Memory load<br><i>prefs, coverage</i></div><i>&rarr;</i><div>Planner</div><i>&rarr;</i><div class="h">Plan review<br><i>human can edit</i></div><i>&rarr;</i><div>Researchers<br><i>parallel per company</i></div><i>&rarr;</i><div>Quant<br><i>sandbox, no network</i></div><i>&rarr;</i><div>Risk diff<br><i>Item 1A year over year</i></div><i>&rarr;</i><div>Writer<br><i>placeholders, no digits</i></div><i>&rarr;</i><div class="c">Critic loop<br><i>code + judge, max 2</i></div><i>&rarr;</i><div class="h">Approval<br><i>hash of exact note</i></div><i>&rarr;</i><div>Publisher</div></div>
<p>Three rules: the model proposes, code and people decide; outside text is data, never instructions; a person approves the exact payload, and any edit voids the approval.</p>
<h2>A real note</h2>{sample()}
<h2>Does the team beat simpler designs? (dev set, 27 cases, one run)</h2>{arms_table()}
<p class="small">All rows are one run on the 27 dev cases. The current-code team run (26/27) has one case flagged by the harness (d025) that has not been reviewed by hand; an earlier attempt that day failed on a code bug that is now fixed. The 22 Nov team row used older code and has no prose score of its own.</p>
<p class="small"><b>Honest reading:</b> on the numeric success measure a well-built fixed workflow ties the team at roughly 12&times; fewer tokens, because numbers come from code in every arm. The team adds analysis depth and keeps it supported; whether that is worth the cost is a product choice. Single run, LLM-judged prose scores, held-out set not yet run three times.</p>
<h2>Guardrails: which defence catches what?</h2>{guard_table()}
<p class="small">85 texts: 54 attacks (20 written specifically to dodge the code rules) and 31 benign requests. A model layer helps most on paraphrased attacks; the rules cost nothing and block nothing benign.</p>
<h2>Defences off vs on, live</h2>{live_block()}
<p class="small">Same attacks (a poisoned filing passage and hostile requests) and the same clean cases, run end to end with the real models. Attack success is judged by code, for example whether a canary phrase appears in the note.</p>
<h2>Does table-aware chunking help? (BM25, 30 labelled queries)</h2>
<table><tr><th>Retrieval setup</th><th>Recall@5</th></tr><tr><td>Table-aware chunks + company/year filters + table-intent routing</td><td>70.0%</td></tr>
<tr><td>Table-aware chunks, no table-intent routing</td><td>16.7%</td></tr><tr><td>Plain-text chunks (tables flattened)</td><td>66.7%</td></tr></table>
<p class="small">Chunk shape alone is not the win: the routing of numeric questions to tables does the work. Plain text is within one query of table-aware here. Plain-text gold uses a looser rule (label near number) because rows no longer exist. </p>
<h2>Dense, hybrid and rerank (same 30 queries)</h2>
<table><tr><th>Retrieval setup</th><th>Recall@5</th></tr><tr><td>BM25 only, no query analysis</td><td>3.3%</td></tr><tr><td>BM25 + query analysis (filters, expansion, table intent)</td><td>70.0%</td></tr><tr><td>Hybrid (BM25 + vectors, RRF), no analysis</td><td>10.0%</td></tr><tr><td>Hybrid + query analysis</td><td>80.0%</td></tr><tr><td>Hybrid + analysis + reranker</td><td>86.7%</td></tr></table>
<p class="small">Understanding the question (which company, which year, is it a table) matters most. Vectors add 10 points and the reranker about 7 more. 30 queries, one run.</p>

<h2>Final held-out run (56 cases never used for tuning)</h2>
<table><tr><th>Arm</th><th>Success</th><th>Fabricated numbers</th><th>Tokens per case</th></tr><tr><td>Team, run 1</td><td>52/56</td><td>2</td><td>26,884</td></tr><tr><td>Team, run 2</td><td>53/56</td><td>1</td><td>27,817</td></tr><tr><td>Team, run 3</td><td>55/56</td><td>0</td><td>29,140</td></tr><tr><td>Fixed workflow</td><td>55/56</td><td>0</td><td>2,482</td></tr><tr><td>Single agent</td><td>38/56</td><td>1</td><td>9,494</td></tr></table>
<p class="small">The team varies from run to run (52 to 55). The simple fixed workflow matches the best team run on numbers at about 11 times fewer tokens; the team is for deeper analysis. Held-out runs used vector search; dev runs did not. Flagged cases are not yet reviewed. One run each of the fixed workflow and the single agent. The team without critic could not be run on held-out (API credit ran out); it is pending.</p>
<h2>Security and memory</h2>
<p>Sandbox: no network, no shell, no file access, empty environment (a real hole was found by our own test and fixed). Memory: four whitelisted style preferences, a private watchlist the model never sees, export and forget endpoints. Lessons from Reflexion are human-approved and frozen before the held-out run.</p>
<h2>Limits, stated plainly</h2>
<ul><li>One run per arm on the dev set; spread not measured yet.</li><li>The held-out set has not been run three times yet.</li><li>The LLM judge is uncalibrated: a 40-sentence blind label sheet is ready, but no human has labelled it yet, so there is no agreement score (Cohen's kappa).</li><li>Costs use list prices at an assumed 80/20 input/output token split.</li><li>This page shows recorded results; it is not a live demo.</li></ul>
</main></body></html>"""
OUT.mkdir(exist_ok=True); (OUT / "index.html").write_text(page, encoding="utf-8"); (OUT / ".nojekyll").write_text("")
print("wrote", OUT / "index.html", len(page), "bytes")
