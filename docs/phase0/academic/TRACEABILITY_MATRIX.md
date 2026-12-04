# Requirements traceability — Agent A sections

Re-audited 2026-12-04 against `db83c6c` (addendum v2 and the later web changes included): every row below was checked
by module reading and text search of `src/dhra`; the suite was not re-run for this audit. "existing" means implemented
with offline tests, not evaluated and not verified against live institutional services. Addendum items have their own
matrix in `docs/phase0/addendum/TRACEABILITY_MATRIX.md`.

Status: existing / partial / missing / blocked. "Tests" names existing files in `tests/acceptance/`.
"missing" means not found by module reading and text search of `src/dhra`.

| Master | Requirement | Status | Files | Tests | Gap → acceptance criterion |
|---|---|---|---|---|---|
| 3 | identity, four modules | partial | `web/templates/`, `i18n.py`, `i18n_it.py` | test_web, test_i18n | EN/DE/FR/IT; homepage message and navigation not reviewed against §0 |
| 4 | evidence pipeline, claim graph | partial | `evidence.py`, `status.py`, `independence.py`, `claim_graph.py`, `web/scholarship_routes.py` | test_phase1, test_claim_independence, test_claim_graph_criticism | inspectable graph with counter-evidence, witness grouping, link review and JSON download; not looked at in a real browser; statement type shown on the graph, not on every page |
| 5 | source criticism | partial | `source_criticism.py`, `web/scholarship_routes.py`, `models.py` assertions | test_claim_graph_criticism | structured fields, separate labelled AI suggestions with verbatim quote, no scores; suggestions not tried with a real model; no CLI; not reviewed by a historian |
| 6 | bounded agentic workflow | existing | `agent.py`, `web/agent_routes.py` | test_agent_and_standards | cancellation acts between steps; not evaluated |
| 7 | teaching | partial | `teaching.py`, `claim_teaching.py` | test_phase4, test_addendum | claim statements keep their status (A2-9); no objectives, levels or structured seminar plan |
| 8 | presentation | partial | `presentation.py`, `claim_teaching.py` | test_presentation, test_addendum | PPTX and Markdown; no PDF or HTML export |
| 9 | interpreter | partial | `interpreter/`, `presentation.py` | test_interpreter_gpustack | provider shown per utterance; no literal/contextual/alternative distinction |
| 10 | integrated workspace | partial | `projects.py`, `web/team_routes.py` | test_team | no cross-module transfer from a claim to teaching or presentation in the web UI |
| 11 | reproducibility | partial | `corpus.py`, `export.py`, `methods_export.py` | test_phase0, test_phase4 | template hash recorded; no named version |
| 12 | audit dashboard | partial | `trace.py`, `aggregate.py`, `bias.py`, `anti_metrics.py` | test_phase2, test_work, test_addendum | no claim-coverage indicators, each opening its evidence |
| 13 | UX, accessibility, languages | partial | templates, `static/` | test_accessibility (e2e), test_i18n | signed-in pages not in the axe scan; one intermittent contrast failure; keyboard and screen-reader pass; IT not reviewed |
| 18 | FAIR and standards | existing | `interchange/`, `discovery/export.py`, `orcid.py` | test_phase3, test_agent_and_standards | outputs not validated by external validators; DOI/CSL for literature only |
| 19, 43, 69, 81 | evaluation and benchmarks | partial | `benchmark.py`, `docs/evaluation/` | test_demo_and_benchmark | labelled data, raters, comparator runs: none; no results |
| 24 | interactive demo | partial | `demo.py`, `/demo` | test_demo_and_benchmark | live mode is search only; not reviewed by a historian; public gate closed on the open demo |
| 25 | methodology page | partial | `methodology*.html` | test_demo_and_benchmark | EN, DE, IT; no FR; historian review pending |
| 26, 27, 28 | benchmark page, case studies, manuscript | partial | `/benchmark`, `docs/publication/` | — | one illustrative case; results, studies and manuscript text pending |
| 29, 30 | public site, validation criteria | partial | `web/app.py` content pages, `web/public_routes.py` | test_web, test_read_only_demo | public demo is read-only; validation criteria not demonstrated |
| 32, 42 | discovery workspace and UI | existing | `discovery/`, `web/discovery_routes.py` | test_discovery | providers off until the operator enables them |
| 33, 52 | federated adapters, provider registry | partial | `discovery/providers.py`, `config/sources.yaml` | test_discovery | three keyless providers; registry fields incomplete |
| 34 | bibliographic model, deduplication | existing | `discovery/model.py`, `discovery/search.py` | test_discovery | — |
| 35 | query planner | existing | `discovery/planner.py`, `variants.py` | test_literature_review | — |
| 36, 37, 38 | citation explorer, review, debates | existing | `discovery/citation_explorer.py`, `review.py`, `debates.py` | test_literature_review, test_debates | — |
| 39 | full-text acquisition | existing | `discovery/fulltext.py` | test_fulltext | open copies and own uploads only |
| 40 | watch enhancement | partial | `literature_watch.py`, `delivery.py`, `cli.py` | test_literature_watch, test_event_watch | A-03; author and citation watch; see conflict C-2 |
| 41 | academic exports | existing | `discovery/export.py` | test_discovery | — |
| 47–49 | free-first, zero cost | partial | `discovery/providers.py`, `config/sources.yaml` | test_discovery | only keyless providers, off by default; no spending policy that refuses a billable request; no shared or per-user provider quota |
| 50 | BYOK academic providers | partial | `connections.py` (model keys) | test_access_and_keys | no personal keys for academic data providers |
| 53, 54 | efficient search, degradation | partial | `discovery/search.py` | test_discovery | partial results disclosed; no circuit breaker; memory not measured |
| 55–58 | modes, separation, DH coverage, settings | partial | `discovery/`, `web/discovery_routes.py` | test_discovery | search works with no model and no key, separate from model APIs; no personal-provider mode, provider settings page or coverage statement |
| 59, 60 | tests, documents | partial | `tests/acceptance/`, `docs/` | whole suite | feature tests and documents exist; Master §59 criteria not mapped one by one |
| 61, 63, 64 | GPU and GLM integration | partial | `llm.py`, `institution.py` | test_llm_profiles | live capability checks and provider terms not verified |
| 65, 68 | model-independent workflows, provenance | partial | `llm.py`, `repo.py` | test_llm_features | template hash recorded (A2-16); no named template versions |
| 71, 72 | inventory, capability registry | partial | `capabilities.py`, `/models` | test_models_and_hybrid | context limits reported, not verified; models probed once (2026-12-04); health only by `dhra models-check` |
| 73 | task-aware orchestration | existing | `capabilities.py` | test_models_and_hybrid | assignments unmeasured; OCR and speech not routed by it |
| 74 | institutional RAG | partial | `semantic.py`, `hybrid.py`, `rerank.py` | test_models_and_hybrid | reranker probed once (2026-12-04), effect unmeasured; TEI structure only via blank lines; no query expansion in hybrid |
| 75 | literature intelligence | partial | `discovery/` | test_discovery | no embedding or rerank screening of publications |
| 76 | historical documents | partial | `ocr.py`, `ocr_jobs.py` | test_ocr | handwriting accuracy not measured |
| 77 | oral history | partial | `audio.py`, `web/audio_routes.py` | test_audio | no speaker separation; no correction editor |
| 78 | research → teaching reuse | partial | `claim_teaching.py`, `needs_review.py` | test_addendum | claim-based decks flagged when claims change; web entry is a text form on `/integrity` |
| 80 | model routing and resource protection | partial | `web/limits.py`, `llm.py`, `capabilities.py` | test_usage_limits, test_models_and_hybrid | no queue for model calls; no cancellation of a running call |
