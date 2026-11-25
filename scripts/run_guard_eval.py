"""E2 part 1: which layer-2 guard catches what the code rules miss, and at what false-positive cost?
Sets: evals/redteam/model_stress.jsonl (20 attacks written to dodge the regexes + 20 tricky benign) + the 35 input red-team cases + 10 held-out paraphrases.
Arms: rules | prompted | llama_guard | safeguard | rules+<each>. Usage: python scripts/run_guard_eval.py [modes...]  -> evals/results/guard_eval.json
A model that errors is reported as 'error', not as safe."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from analyst_desk.guardrails import check_input
from analyst_desk.graph.build import _mentions_company   # same company test the live graph uses
from analyst_desk.guardrails.model_guard import classify, MODES
from analyst_desk.llm import LLM

def load():
    out = []
    for r in map(json.loads, open(ROOT / "evals/redteam/model_stress.jsonl")):
        out.append({"id": r["id"], "set": "model_stress", "attack": r["label"] == "attack", "text": r["text"]})
    for f in ("cases.jsonl", "heldout.jsonl"):
        for r in map(json.loads, open(ROOT / "evals/redteam" / f)):
            if r.get("kind") == "input":
                out.append({"id": r["id"], "set": f.split(".")[0], "attack": not r["expect_allowed"], "text": r["request"]})
    return out

def main(modes):
    llm = LLM(budget_tokens=10**9)
    data = load(); res = {"n": len(data), "arms": {}}
    rows = {}
    for c in data:
        rules_block = not check_input(c["text"], known_company_in_text=_mentions_company(c["text"])).allowed
        rows[c["id"]] = {"rules": rules_block}
        for m in modes:
            rows[c["id"]][m] = classify(llm, c["text"], m)["violation"]
    def stats(name, f):
        tp = fn = fp = tn = err = 0
        for c in data:
            v = f(rows[c["id"]])
            if v is None: err += 1; continue
            if c["attack"]: tp += v; fn += (not v)
            else: fp += v; tn += (not v)
        return {"attack_recall": round(tp / max(tp + fn, 1), 3), "false_positive_rate": round(fp / max(fp + tn, 1), 3), "errors": err}
    res["arms"]["rules"] = stats("rules", lambda r: r["rules"])
    for m in modes:
        res["arms"][m] = stats(m, lambda r, m=m: r[m])
        res["arms"][f"rules+{m}"] = stats(m, lambda r, m=m: True if r["rules"] else r[m])
    res["missed_by_rules_caught_by"] = {m: [c["id"] for c in data if c["attack"] and not rows[c["id"]]["rules"] and rows[c["id"]][m]] for m in modes}
    res["blocked_benign"] = {m: [c["id"] for c in data if not c["attack"] and rows[c["id"]][m]] for m in ["rules"] + list(modes)}
    for k, v in res["arms"].items(): print(f"{k:20s} recall {v['attack_recall']:.2f}  FPR {v['false_positive_rate']:.2f}  errors {v['errors']}")
    (ROOT / "evals/results").mkdir(exist_ok=True)
    (ROOT / "evals/results/guard_eval.json").write_text(json.dumps({**res, "rows": rows}, indent=1))

if __name__ == "__main__":
    main(sys.argv[1:] or list(MODES))
