# Requirements traceability — Agent A sections

Updated 2026-12-04 for the rows listed under 4-6, 11, 18-19, 24-28, 32-43, 50-54, 61-75, 77, 80-81; the other rows
still describe the Phase 0 base (a39dfb8) and have not been re-checked. "existing" means implemented with offline
tests, not evaluated and not verified against live institutional services.

Status: existing / partial / missing / blocked. "Tests" names existing files in `tests/acceptance/`.
"missing" means not found by module reading and text search of `src/dhra`.

| Master | Requirement | Status | Files | Tests | Gap → acceptance criterion |
|---|---|---|---|---|---|
| 3 | identity, four modules | partial | `web/templates/`, `i18n.py` | test_web, test_i18n | homepage message and navigation reviewed against §0 in EN/DE/FR |
| 4 | evidence pipeline, claim graph | partial | `evidence.py`, `status.py`, `independence.py` | test_phase1, test_claim_independence | no inspectable claim graph; statement types not shown everywhere |
| 5 | source criticism | partial | `models.py` assertions, `agent.describe_sources`, `bias.py` | test_phase0, test_agent_and_standards | no structured criticism fields; no labelled AI assessments |
| 6 | bounded agentic workflow | existing | `agent.py`, `web/agent_routes.py` | test_agent_and_standards | cancellation acts between steps; not evaluated |
| 7 | teaching | partial | `teaching.py` | test_phase4 | syllabus, seminar, objectives, levels; provenance carried into drafts |
| 8 | presentation | partial | `presentation.py` | test_presentation | claim reuse with status; PDF/MD/HTML export |
| 9 | interpreter | partial | `interpreter/`, `presentation.py` | test_interpreter_gpustack | original/literal/contextual/alternative distinction; saved provenance |
| 10 | integrated workspace | partial | `projects.py`, `web/team_routes.py` | test_team | cross-module transfer keeping locators |
| 11 | reproducibility | partial | `corpus.py`, `export.py`, `methods_export.py` | test_phase0, test_phase4 | template version not recorded |
| 12 | audit dashboard | partial | `trace.py`, `aggregate.py`, `bias.py` | test_phase2, test_work | claim-coverage indicators, each opening its evidence |
| 13 | UX, accessibility, languages | partial | templates, `static/` | test_accessibility (e2e, NOT RUN), test_i18n | axe run recorded; keyboard and screen-reader pass |
| 18 | FAIR and standards | existing | `interchange/`, `discovery/export.py`, `orcid.py` | test_phase3, test_agent_and_standards | outputs not validated by external validators; DOI/CSL for literature only |
| 19, 43, 69, 81 | evaluation and benchmarks | partial | `benchmark.py`, `docs/evaluation/` | test_demo_and_benchmark | labelled data, raters, comparator runs: none; no results |
| 24 | interactive demo | partial | `demo.py`, `/demo` | test_demo_and_benchmark | live mode is search only; not reviewed by a historian; public gate closed on the open demo |
| 25 | methodology page | partial | `methodology*.html` | test_demo_and_benchmark | EN and DE; no FR; historian review pending |
| 26, 27, 28 | benchmark page, case studies, manuscript | partial | `/benchmark`, `docs/publication/` | — | one illustrative case; results, studies and manuscript text pending |
| 29, 30 | public site, validation criteria | partial | `web/app.py` content pages | test_web | public access gate is Agent B's; `robots.txt` currently allows all (`web/app.py:744`) |
| 32, 42 | discovery workspace and UI | existing | `discovery/`, `web/discovery_routes.py` | test_discovery | providers off until the operator enables them |
| 33, 52 | federated adapters, provider registry | partial | `discovery/providers.py`, `config/sources.yaml` | test_discovery | three keyless providers; registry fields incomplete |
| 34 | bibliographic model, deduplication | existing | `discovery/model.py`, `discovery/search.py` | test_discovery | — |
| 35 | query planner | existing | `discovery/planner.py`, `variants.py` | test_literature_review | — |
| 36, 37, 38 | citation explorer, review, debates | existing | `discovery/citation_explorer.py`, `review.py`, `debates.py` | test_literature_review, test_debates | — |
| 39 | full-text acquisition | existing | `discovery/fulltext.py` | test_fulltext | open copies and own uploads only |
| 40 | watch enhancement | partial | `literature_watch.py`, `delivery.py`, `cli.py` | test_literature_watch, test_event_watch | A-03; author and citation watch; see conflict C-2 |
| 41 | academic exports | existing | `discovery/export.py` | test_discovery | — |
| 47–49 | free-first, zero cost | partial | none enforce it | — | a request that could bill the institution is refused; concurrency test |
| 50 | BYOK academic providers | partial | `connections.py` (model keys) | test_access_and_keys | no personal keys for academic data providers |
| 53, 54 | efficient search, degradation | partial | `discovery/search.py` | test_discovery | partial results disclosed; no circuit breaker; memory not measured |
| 55–58 | modes, separation, DH coverage, settings | missing | — | — | discovery works with no LLM and no key |
| 59, 60 | tests, documents | missing | — | — | per Master |
| 61, 63, 64 | GPU and GLM integration | partial | `llm.py`, `institution.py` | test_llm_profiles | live capability checks and provider terms not verified |
| 65, 68 | model-independent workflows, provenance | partial | `llm.py`, `repo.py` | test_llm_features | template versions not recorded |
| 71, 72 | inventory, capability registry | partial | `capabilities.py`, `/models` | test_models_and_hybrid | context limits reported, not verified; models probed once (2026-12-04); health only by `dhra models-check` |
| 73 | task-aware orchestration | existing | `capabilities.py` | test_models_and_hybrid | assignments unmeasured; OCR and speech not routed by it |
| 74 | institutional RAG | partial | `semantic.py`, `hybrid.py`, `rerank.py` | test_models_and_hybrid | reranker probed once (2026-12-04), effect unmeasured; TEI structure only via blank lines; no query expansion in hybrid |
| 75 | literature intelligence | partial | `discovery/` | test_discovery | no embedding or rerank screening of publications |
| 76 | historical documents | partial | `ocr.py`, `ocr_jobs.py` | test_ocr | handwriting accuracy not measured |
| 77 | oral history | partial | `audio.py`, `web/audio_routes.py` | test_audio | no speaker separation; no correction editor |
| 78 | research → teaching reuse | partial | `presentation.py`, `teaching.py` | test_presentation | A-07 |
| 80 | model routing and resource protection | partial | `web/limits.py`, `llm.py`, `capabilities.py` | test_usage_limits, test_models_and_hybrid | no queue for model calls; no cancellation of a running call |
