# Phase 0 — Academic audit, executive summary (Agent A)

Date: 2026-12-03. Base: `a39dfb8`. Branch: `feature/academic-development`. No production code changed.

## Baseline tests (run in this worktree, `PYTHONPATH=src`, `pytest`)

524 passed, 1 skipped (`tests/acceptance/test_phase3.py:274`, live Zenodo test), 11 deselected
(`e2e` browser/axe tests, not run), 1 warning, 130.86 s.

## Verdict

The evidence core (event log, corpus versions, literal locator-bound retrieval, verbatim check, E1–E8, export
round trip) exists and is the right base. Most of the Master's new academic scope (federated discovery, citation
explorer, review workspace, hybrid RAG, audio documents, demo, benchmark, case studies, manuscript) is missing.
Two defects in the existing core should be fixed before any new feature.

## Findings

| ID | Sev. | Finding | Evidence |
|---|---|---|---|
| A-01 | P0 | With "run independence" ticked, contradicting and negating locators are silently dropped; a contested claim is stored as E2. Reproduced. | `src/dhra/web/app.py:1244-1245`; `repo.py:409-476` takes no such arguments |
| A-02 | P0 | Pairs below trigram similarity 0.08 are verdicted INDEPENDENT, so an English report and its German rendering become E2. Reproduced. Build Spec §0.4 and §7.3 prefer UNDETERMINED. | `independence.py:140-141`, `:219-228`; `repo.py:446-464` |
| A-03 | P1 | Literature Watch calls OpenAlex without registry entry, rate limiter or `tool.invoked` event, so I11 is not applied and the queries are absent from the methods statement. | `literature_watch.py:105-135`; `config/sources.yaml` (only `zenodo`); `methods_export.py` `query_set` filters `search_evidence` |
| A-04 | P1 | OpenAlex now meters usage with a daily allowance per key; the client is keyless and has no quota handling. | `literature_watch.py:124-135`; `PROVIDER_ELIGIBILITY_MATRIX.md` |
| A-05 | P1 | Methods statement records model, purpose and time only; prompt hash and parameters stay in the log; no provider or environment is recorded. | `methods_export.py` (`ModelInvocationRecord`); `repo.py:502-509`; `llm.py` `log_and_complete` |
| A-06 | P1 | Representative of a descent cluster is `sorted(members)[0]` and other members are excluded without confirmation; Build Spec §7.3 gives the choice to the researcher. | `independence.py` end of `cluster_by_descent`; `repo.py:434-440` |
| A-07 | P2 | Presentation and teaching drafts carry no epistemic status; chat narrative is not checked claim by claim against its excerpts. | `presentation.py`, `teaching.py`, `chat.py` |
| A-08 | P2 | Interpreter keeps every configured external provider as fallback after the preferred one. The VM example leaves those keys empty, so there it depends on configuration only. Read-aloud uses online edge-tts. | `interpreter/translate.py` `_translate_with_fallback`; `deploy/vm/.env.example:66-72` |

A-02, A-05, A-07 and A-08 also concern enforcement owned by Agent B.

## Current architecture

```mermaid
flowchart LR
  U[Browser / CLI / MCP client] --> W[FastAPI web, cli.py, mcp_server.py]
  W --> R[DHRARepo]
  R --> E[(events.jsonl, append-only)]
  R --> B[(blob store)]
  E --> P[projection] --> I[(FTS5 index)]
  P --> V[(vectors.db cache)]
  W --> EV[evidence / status / independence / bias / disconfirm]
  W --> LLM[llm.py profiles: OpenAI-compatible]
  W --> OCR[ocr.py: tesseract / Anthropic / OpenAI-vision]
  W --> EXT[OpenAlex, Zenodo, Zotero, IIIF, SearXNG, RSS/iCal]
  W --> INT[/interpreter: STT, translation, TTS/]
  EV --> R
```

## Status after the fixes (2026-12-03, feature branch only; not merged, not deployed)

The text above describes `a39dfb8`, where no production code had been changed.

| Finding | Status |
|---|---|
| A-01, A-02, A-06 | fixed (74fd631), tightened after Agent B's review (RA-01..RA-11); awaiting B's re-check |
| A-03, A-04 | fixed |
| A-05 | partly: prompt hash, profile and parameters recorded; no "institutional / external" label yet |
| A-07 | partly: deck excerpts carry claim status; chat narrative and teaching drafts open |
| A-08 | fixed |
| S-15 (actor on claim assessment) | fixed |
