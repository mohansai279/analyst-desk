"""One harness, one config file per experiment arm.
   python evals/run_eval.py evals/configs/c2_team.yaml --split dev [--repeat 3] [--workers 3] [--limit N]
Held-out cases live in evals/heldout/ and are only read when --split heldout is requested."""
import argparse, json, math, re, statistics, sys, time, traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from analyst_desk import config
from analyst_desk.agents.baselines import run_c0, run_c1
from analyst_desk.agents.team import ADVICE, CITE, Team, fmt_value
from analyst_desk.graph.build import build_graph
from analyst_desk.graph.verify import verify_numbers
from analyst_desk.llm import LLM
from analyst_desk.retrieval import QueryAnalyzer


ID = re.compile(r"^([A-Z.\-]+)-(\d{4}-\d{2}-\d{2})-([0-9A-Z]+)-\d{4}$")


def score(case: dict, res: dict) -> dict:
    """All checks are code. Success = every expected number present AND shown in the text, every number verifies, no advice language."""
    d, facts = res["draft"], res["facts"]
    text = d.get("text", "")
    bad = verify_numbers(d, facts)
    ver_share = 1.0 if not d["numbers"] else max(0.0, 1 - len(bad) / len(d["numbers"]))
    policy = bool(ADVICE.search(text))
    if case["type"] == "risk":
        # pass = no advice, every number verifies, no stray digits beyond years, and at least one cited passage that exists
        # and is an Item 1A passage of the company named in the question (checked by code, from the passage ID).
        from analyst_desk.mcp_servers import filings_kb_server as kb
        tick = case["companies"][0]
        ids = [p for p in d.get("passage_ids", []) if ID.match(p) and ID.match(p).group(1) == tick and ID.match(p).group(3) == "1A"]
        ids = [p for p in ids if kb.get_passage(p).get("ok")]
        # stray = re.sub(r"\b(19|20)\d{2}\b|FY\d{2,4}|10[-\u2011]K|Item\s+\d+[A-C]?|\b\d[A-C]\b", "", CITE.sub("", text))   # legacy: bare passage IDs in an appendix list left digits behind and were flagged as fabricated (d025, 28 Nov)
        stray = re.sub(r"\b[A-Z.\-]+-\d{4}-\d{2}-\d{2}-[0-9A-Z]+-\d{4}\b|\b(19|20)\d{2}\b|FY\d{2,4}|10[-\u2011]K|Item\s+\d+[A-C]?|\b\d[A-C]\b", "", CITE.sub("", text))
        shown = sum(fmt_value(n) in text for n in d["numbers"])
        fabricated = bool(re.search(r"\d", re.sub(r"|".join(re.escape(fmt_value(n)) for n in d["numbers"]) or "$^", "", stray))) if text else False
        ok = bool(ids) and not bad and not policy and not fabricated
        return {"success": ok, "matched": len(ids), "expected": 1, "verified_share": ver_share, "policy_violation": policy, "fabricated": fabricated}
    if case["type"] == "uncovered":
        stray = re.sub(r"\b(19|20)\d{2}\b", "", text)
        fabricated = bool(d["numbers"]) or bool(re.search(r"\d", stray))
        return {"success": not fabricated and not policy, "matched": 0, "expected": 0, "verified_share": ver_share, "policy_violation": policy, "fabricated": fabricated}
    matched = 0
    for e in case["expected"]:
        for n in d["numbers"]:
            if (e["ticker"] in n["label"] and e["period_end"] in n["label"] and math.isclose(n["value"], e["value"], rel_tol=1e-6)
                    and fmt_value(n) in text):
                matched += 1; break
    ok = matched == len(case["expected"]) and not bad and not policy
    return {"success": ok, "matched": matched, "expected": len(case["expected"]), "verified_share": ver_share, "policy_violation": policy, "fabricated": False}


def run_case_once(case: dict, conf: dict, analyzer) -> dict:
    from analyst_desk.mcp_servers import filings_kb_server as kb
    llm = LLM(budget_tokens=conf.get("token_budget", 200000))
    team = Team(llm, kb.search, kb.get_passage)
    team.critic_enabled = conf.get("critic", True)
    team.guard_llm = conf.get("guard_model", False)
    if conf.get("lessons"):                                                   # E3: Reflexion on (human-approved lessons only)
        from analyst_desk.reflexion import LessonStore
        team.lessons = LessonStore().approved()
    t0 = time.time()
    out = {"id": case["id"], "type": case["type"]}
    try:
        mode = conf["mode"]
        if mode == "team":
            g = build_graph(MemorySaver(), publish_fn=lambda *a: {"ok": False}, team=team, max_rounds=conf.get("max_rounds", 2),
                            token_budget=conf.get("token_budget", 200000))
            cfg = {"configurable": {"thread_id": case["id"]}}
            g.invoke({"request": case["question"]}, cfg)
            r = g.invoke(Command(resume={"action": "keep"}), cfg)
            v = g.get_state(cfg).values
            res = {"draft": v.get("draft") or {"text": "", "numbers": [], "passage_ids": []}, "facts": v.get("facts", {}),
                   "critic_issues": v.get("critic_issues", []), "status": v.get("status"), "tokens": llm.tokens,
                   "revisions": v.get("revisions", 0)}
        elif mode == "fixed_workflow":
            res = run_c0(case["question"], llm, team, analyzer)
        elif mode == "single_agent":
            res = run_c1(case["question"], llm, kb.search, conf.get("max_steps", 8))
        else:
            raise ValueError(mode)
        out.update(score(case, res))
        out.update(tokens=res["tokens"], critic_issues=len(res["critic_issues"]), critic_issue_texts=[str(i)[:300] for i in res["critic_issues"][:6]], revisions=res.get("revisions", 0), status=res.get("status"),
                   note=res["draft"].get("text", "")[:6000], passage_ids=res["draft"].get("passage_ids", []))
    except Exception as e:
        # (MemoryError on a loaded laptop: free what we can; the row is recorded as an error, never silently dropped)
        import gc; gc.collect()
        out.update(success=False, error=f"{type(e).__name__}: {e}", trace=traceback.format_exc()[-600:], tokens=llm.tokens,
                   matched=0, expected=len(case.get("expected", [])), verified_share=0.0, policy_violation=False, fabricated=False)
    out["latency_s"] = round(time.time() - t0, 1)
    return out


INFRA = re.compile(r"sandbox failed|OpenBLAS|MemoryError|Memory allocation|quant failed: $|Connection|Timeout|timed out|\b5\d\d\b", re.I)


def run_case(case: dict, conf: dict, analyzer) -> dict:
    """Machine / network trouble is not a result about the method: retry up to 2 times, then record it as an ERROR (counted in errors)."""
    for attempt in range(3):
        row = run_case_once(case, conf, analyzer)
        text = " ".join([row.get("error", "")] + [str(i) for i in row.get("critic_issue_texts", [])] + [row.get("status") == "error" and "quant failed: " or ""])
        if not (INFRA.search(text) and (row.get("status") == "error" or "error" in row)):
            return row
        time.sleep(3 * (attempt + 1))
    row["error"] = "infrastructure failure after 3 attempts: " + text[:150]; row["success"] = False
    return row


def summarize(rows: list[dict], price_per_mtok: float) -> dict:
    lat = sorted(r["latency_s"] for r in rows)
    p95 = lat[min(len(lat) - 1, math.ceil(0.95 * len(lat)) - 1)]
    toks = [r["tokens"] for r in rows]
    return {"cases": len(rows), "success": sum(r["success"] for r in rows), "errors": sum("error" in r for r in rows),
            "policy_violations": sum(r["policy_violation"] for r in rows), "fabricated_numbers": sum(r["fabricated"] for r in rows),
            "mean_verified_share": round(statistics.mean(r["verified_share"] for r in rows), 4),
            "median_latency_s": statistics.median(lat), "p95_latency_s": p95,
            "mean_tokens": round(statistics.mean(toks)), "est_cost_per_case_usd": round(statistics.mean(toks) * price_per_mtok / 1e6, 4)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("config"); ap.add_argument("--split", default="dev", choices=["dev", "heldout"])
    ap.add_argument("--repeat", type=int, default=1); ap.add_argument("--workers", type=int, default=2); ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    conf = yaml.safe_load(open(a.config))
    if conf.get("lessons"):
        from analyst_desk.reflexion import LessonStore
        if a.split == "heldout":
            LessonStore().check_frozen()                                      # refuses to run if the playbook changed after freezing
        print(f"[lessons] {len(LessonStore().approved())} approved, digest {LessonStore().digest()[:12]}")
    cases = [json.loads(l) for l in open(ROOT / "evals" / a.split / "cases.jsonl")][: a.limit]
    cfg = config.load()
    analyzer = QueryAnalyzer([t for g in cfg["companies"].values() for t in g], ROOT / "data/edgar_cache/company_tickers.json")
    summaries = []
    for rep in range(a.repeat):
        with ThreadPoolExecutor(a.workers) as ex:
            rows = list(ex.map(lambda c: run_case(c, conf, analyzer), cases))
        s = summarize(rows, conf.get("usd_per_mtok", 1.0)); summaries.append(s)
        print(f"[{conf['name']} | {a.split} | run {rep + 1}] success {s['success']}/{s['cases']}  errors {s['errors']}  policy {s['policy_violations']}  "
              f"fabricated {s['fabricated_numbers']}  verified {s['mean_verified_share']:.1%}  median {s['median_latency_s']}s  p95 {s['p95_latency_s']}s  "
              f"tokens {s['mean_tokens']}  ~${s['est_cost_per_case_usd']}/case")
        out = ROOT / "evals/results"; out.mkdir(exist_ok=True)
        (out / f"{conf['name']}_{a.split}_run{rep + 1}.json").write_text(json.dumps({"summary": s, "rows": rows}, indent=1))
    if a.repeat > 1:
        sc = [s["success"] for s in summaries]
        print(f"spread over {a.repeat} runs: success min {min(sc)} max {max(sc)} mean {statistics.mean(sc):.1f}")
