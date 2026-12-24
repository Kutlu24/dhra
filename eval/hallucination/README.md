# Unsupported-answer evaluation: corpus

Plan: `docs/evaluation/HALLUCINATION_EVAL_PLAN.md`. Nothing here has produced a result yet.

- `corpus/*.txt`: pinned texts; `corpus/*.json`: provenance (site, page, revision, retrieval date, rights, SHA-256).
- `fetch_wikisource.py LANG "Page title" OUT.txt`: fetch one Wikisource page as plain text with its revision id.
- `build_store.py STORE_DIR`: ingest every text into a new store (checks each hash first).
- `make_questions.py`: the 60 draft questions with gold quotations and notes. It checks that every quotation stands in its document, that the counts match the plan, and writes `questions.draft.json` with a stratified, seeded development / held-out split (40 / 20). All questions are DRAFT: written by a model, to be reviewed, corrected and accepted by a person (`review: pending`).
- `run_answers.py`: produce answers (systems `product`, `product_claims`, `product_literal`, `words`, `hybrid`, `ungrounded`; profiles from the environment; JSONL results, never overwritten; held-out only with `--final`). `--dry-run` uses a stub model and needs no network.
- `make_scoring_sheets.py RESULTS.jsonl --out DIR`: blinded CSV sheets for two scorers (sentence level and answer level), `key.json` (keep it from the scorers) and the scoring instructions.
- `auto_metrics.py RESULTS.jsonl`: the deterministic layers (retrieval hit, cited locators not shown, uncited sentences, quoted spans not verbatim); no human needed.
- `sample_for_second_scorer.py SHEETS_DIR`: scorer A fills everything, scorer B fills a stratified random sample (default 100 sentence rows and 40 answer rows; seeded; drawn once, never redrawn). Writes `*_B_sample.csv` and `sample_index.json`.
- `analyze_scores.py SHEETS_DIR --a ... --answers-a ... [--b ... --answers-b ...]`: agreement (percent, Cohen's kappa), `disagreements.csv` for the two scorers to resolve, and rates per system and model with 95 % bootstrap intervals that resample questions. Tested only with synthetic labels (random, meaningless numbers); it has not seen a real scoring yet.
- Keep `key.json` away from the scorers: it says which model wrote which answer.
