# Judge calibration

1. Open `label_sheet.csv` in Excel. For each row read the sentence and the passage text, and type `supported` or `unsupported`
   in the last column. Judge only whether the passage supports the sentence (paraphrase is fine; extra detail not in the passage is NOT supported).
   Do not look at `key.json` (it holds the LLM judge's answers).
2. Save the file as `label_sheet_done.csv` in this folder.
3. Run `python scripts\kappa.py` -> Cohen's kappa and agreement between you and the LLM judge.
Sampling is deliberately balanced (about 1/3 judge-unsupported) so kappa is not degenerate; it measures agreement, not the judge's overall accuracy.
