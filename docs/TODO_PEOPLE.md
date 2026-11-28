# Steps that need a person (cannot be done honestly by the builder)

1. **Lessons (E3), about 10 minutes.** Run `reflect.bat`, then `review_lessons.bat`. Read each proposed lesson and approve or reject it yourself (this review is the safety design). Tell the builder when done; the lessons arm (`c3_lessons`) then runs on dev.
2. **Judge calibration, about 30 minutes.** Open `evals\\calibration\\label_sheet.csv`, label all 40 sentences yourself (supported / not supported), save as `label_sheet_done.csv`, run `python scripts\\kappa.py`. Do not look at `key.json` first.
3. **Teammate review.** Ask a teammate to read `evals\\heldout\\cases.jsonl` and check each question is clear and answerable. Any fix after this counts as a dev change.
4. **Send the thank-you reply to Prof. Arpit** (draft already written; nothing has been sent).
