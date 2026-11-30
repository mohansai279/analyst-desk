# Risk-change check (Item 1A, newest year vs the year before)

**Who labelled:** an AI assistant, not a person. Nobody on the team hand-labelled these. Treat it as a second reading of the filings, weaker than human ground truth, and say so wherever it is cited.

**Method.** `scripts/make_risk_sheet.py` compares the Item 1A text of the newest fiscal year with the year before (data/passages.jsonl) and lists newer-year sentences with no close word-overlap match in the older year (109 candidates across 9 companies: ADBE, AMZN, CB, GOOGL, GS, MA, MSFT, NVDA, QCOM; MS skipped because its 10-K has no Item 1A headings). Each candidate was then compared with its closest older sentence and labelled `new` (a risk topic not in the older year), `not_new` (a rewording, a dated update of an existing risk, or boilerplate) or `unsure`. File: `evals/risk_labels/risk_sheet_labelled_by_ai.csv`.

**Counts:** 36 new, 63 not_new, 10 unsure (of 109); after the 30 Nov review the 10 unsure became 6 new and 4 not_new, so 42 new and 67 not_new in total. Candidates are only sentences with weak overlap, so this is not a full list of every new risk, and a candidate was judged against its closest older sentence, not the whole prior-year section.

## Check of the system's own risk claims (dev cases d024 to d027, `c2_team_dev_run2.json`)
The system listed topics as "new". A keyword check of the prior-year Item 1A text (`passages.jsonl`) shows several were already there:

| Company | System said new | Found in prior-year Item 1A? |
|---|---|---|
| AMZN | tariff policy and inventory risk | Yes (2 mentions of "tariff" in 2024) |
| AMZN | China-based sellers and suppliers | Yes (3 mentions in 2024) |
| AMZN | legal outcomes and losses beyond reserves | Yes (phrase present in 2024) |
| MA | customer-concentration heading ("Losing a significant portion of business...") | Yes, same sentence in 2024 |
| MA | security vulnerabilities heading | Yes, same sentence in 2024 |
| MA | Mastercard Foundation share-transfer risk | Yes (10 mentions of "Foundation" in 2024) |
| GOOGL | higher investment in technical infrastructure pressuring margins | Yes, same sentence in 2024 |
| ADBE | Item 1C cybersecurity section | Not an Item 1A risk at all (different item) |

Also, AMZN's labelled candidates are all boilerplate or rewordings (no genuinely new topic found), while the system listed three "new" topics for Amazon. The system's own note says a prior-year text was not provided, so it did not actually compare years: it lists risks from the newer year and calls them new. Treat the risk-change feature as unreliable until `risk_diff` is given both years' text. Not fixed (no code change after the held-out runs).

**Caveats:** AI labels; keyword check, not a full read; 4 cases checked directly; sentence-level candidates only; the 10 `unsure` rows were settled on 30 Nov: the assistant compared each with the closest older-year text and proposed a label (7 and 13 not_new, 32 new, 37 new, 38 new, 58 new, 69 new, 78 new, 98 not_new, 107 not_new), and the owner (Mohan Sai) read and agreed. These are proposed by the AI and confirmed by one team member, not an independent human labelling. New column `FINAL_LABEL_CONFIRMED_BY_OWNER` in the CSV.
