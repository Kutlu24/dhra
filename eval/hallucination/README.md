# Unsupported-answer evaluation: corpus

Plan: `docs/evaluation/HALLUCINATION_EVAL_PLAN.md`. Nothing here has produced a result yet.

- `corpus/*.txt`: pinned texts; `corpus/*.json`: provenance (site, page, revision, retrieval date, rights, SHA-256).
- `fetch_wikisource.py LANG "Page title" OUT.txt`: fetch one Wikisource page as plain text with its revision id.
- `build_store.py STORE_DIR`: ingest every text into a new store (checks each hash first).
- Questions, gold notes and scoring sheets come next (plan, sections 4 and 5).
