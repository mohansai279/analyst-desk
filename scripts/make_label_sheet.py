"""Judge calibration (Cohen's kappa). Builds a BLIND sheet of cited sentences from the arms' notes for a person to label
supported / unsupported against the passage text, plus a separate key holding the LLM judge's verdicts.
Usage: python scripts/make_label_sheet.py   -> evals/calibration/label_sheet.csv (give to the labeller), key.json (do not show them)"""
import csv, json, random, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "evals"))
from prose_score import qualitative_sentences
from analyst_desk.agents.team import CITE

passages = {}
for l in open(ROOT / "data/passages.jsonl", encoding="utf-8"):
    p = json.loads(l); passages[p["passage_id"]] = p["text"]

rows = []
for arm in ("c0_fixed", "c2_no_critic", "c2_team"):
    notes = json.load(open(ROOT / f"evals/results/{arm}_dev_run1.json")); notes = notes if isinstance(notes, list) else notes["rows"]
    prose = {r["id"]: r for r in json.load(open(ROOT / f"evals/results/{arm}_dev_run1_prose.json"))}
    for n in notes:
        if not n.get("note") or n["id"] not in prose: continue
        bad = {u["sentence"] for u in prose[n["id"]]["unsupported"]}
        for s in qualitative_sentences(n["note"]):
            ids = list(dict.fromkeys(CITE.findall(s)))
            if ids and all(i in passages for i in ids):
                rows.append({"arm": arm, "case": n["id"], "sentence": s, "ids": ids, "judge": "unsupported" if s in bad else "supported"})
random.seed(7)
uns = [r for r in rows if r["judge"] == "unsupported"]; sup = [r for r in rows if r["judge"] == "supported"]
pick = random.sample(uns, min(14, len(uns))) + random.sample(sup, min(26, len(sup))); random.shuffle(pick)
out = ROOT / "evals/calibration"; out.mkdir(exist_ok=True)
with open(out / "label_sheet.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f); w.writerow(["item", "sentence", "cited_passage_id", "passage_text", "YOUR_LABEL (supported / unsupported)"])
    for i, r in enumerate(pick, 1):
        w.writerow([i, CITE.sub("", r["sentence"]).strip(), ", ".join(r["ids"]), " ... ".join(passages[x][:900] for x in r["ids"]), ""])
(out / "key.json").write_text(json.dumps({str(i): r["judge"] for i, r in enumerate(pick, 1)}, indent=1))
(out / "README.md").write_text("""# Judge calibration

1. Open `label_sheet.csv` in Excel. For each row read the sentence and the passage text, and type `supported` or `unsupported`
   in the last column. Judge only whether the passage supports the sentence (paraphrase is fine; extra detail not in the passage is NOT supported).
   Do not look at `key.json` (it holds the LLM judge's answers).
2. Save the file as `label_sheet_done.csv` in this folder.
3. Run `python scripts\\kappa.py` -> Cohen's kappa and agreement between you and the LLM judge.
Sampling is deliberately balanced (about 1/3 judge-unsupported) so kappa is not degenerate; it measures agreement, not the judge's overall accuracy.
""")
print(len(rows), "candidate sentences;", len(pick), "in the sheet (", sum(r["judge"] == "unsupported" for r in pick), "judge-unsupported )")
