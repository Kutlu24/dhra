# Unsupported-answer evaluation: corpus

Plan: `docs/evaluation/HALLUCINATION_EVAL_PLAN.md`. Nothing here has produced a result yet.

- `corpus/*.txt`: pinned texts; `corpus/*.json`: provenance (site, page, revision, retrieval date, rights, SHA-256).
- `fetch_wikisource.py LANG "Page title" OUT.txt`: fetch one Wikisource page as plain text with its revision id.
- `build_store.py STORE_DIR`: ingest every text into a new store (checks each hash first).
- `make_questions.py`: the 60 draft questions with gold quotations and notes. It checks that every quotation stands in its document, that the counts match the plan, and writes `questions.draft.json` with a stratified, seeded development / held-out split (40 / 20). All questions are DRAFT: written by a model, to be reviewed, corrected and accepted by a person (`review: pending`).
- `run_answers.py`: produce answers (systems `product`, `words`, `ungrounded`; profiles from the environment; JSONL results, never overwritten; held-out only with `--final`). `--dry-run` uses a stub model and needs no network.
- `make_scoring_sheets.py RESULTS.jsonl --out DIR`: blinded CSV sheets for two scorers (sentence level and answer level), `key.json` (keep it from the scorers) and the scoring instructions.
- Next: `analyze_scores.py` (agreement, rates with bootstrap intervals) once there are filled sheets; the real runs need model keys and the accepted questions.
