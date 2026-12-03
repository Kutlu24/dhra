# Requirements traceability — Agent A sections

Status: existing / partial / missing / blocked. "Tests" names existing files in `tests/acceptance/`.
"missing" means not found by module reading and text search of `src/dhra`.

| Master | Requirement | Status | Files | Tests | Gap → acceptance criterion |
|---|---|---|---|---|---|
| 3 | identity, four modules | partial | `web/templates/`, `i18n.py` | test_web, test_i18n | homepage message and navigation reviewed against §0 in EN/DE/FR |
| 4 | evidence pipeline, claim graph | partial | `evidence.py`, `status.py`, `provenance.py` | test_phase1, test_phase2 | A-01, A-02 fixed; inspectable claim graph; statement types shown |
| 5 | source criticism | partial | `models.py` assertions, `calendar.py`, `bias.py` | test_phase0, test_phase3 | structured criticism fields as assertions, AI assessments labelled |
| 6 | bounded agentic workflow | missing | (building blocks: `permissions.py`, `trace.py`) | — | plan, step/token/time limits, cancel, approval, audit |
| 7 | teaching | partial | `teaching.py` | test_phase4 | syllabus, seminar, objectives, levels; provenance carried into drafts |
| 8 | presentation | partial | `presentation.py` | test_presentation | claim reuse with status; PDF/MD/HTML export |
| 9 | interpreter | partial | `interpreter/`, `presentation.py` | test_interpreter_gpustack | original/literal/contextual/alternative distinction; saved provenance |
| 10 | integrated workspace | partial | `projects.py`, `web/team_routes.py` | test_team | cross-module transfer keeping locators |
| 11 | reproducibility | partial | `corpus.py`, `export.py`, `methods_export.py` | test_phase0, test_phase4 | A-05; template version and retrieval configuration recorded |
| 12 | audit dashboard | partial | `trace.py`, `aggregate.py`, `bias.py` | test_phase2, test_work | claim-coverage indicators, each opening its evidence |
| 13 | UX, accessibility, languages | partial | templates, `static/` | test_accessibility (e2e, NOT RUN), test_i18n | axe run recorded; keyboard and screen-reader pass |
| 18 | FAIR and standards | partial | `interchange/`, `importers.py` | test_phase3, test_more | RIS/BibTeX/CSL missing; PROV-O, Dublin Core, ORCID missing |
| 19, 43, 69, 81 | evaluation and benchmarks | missing | — | — | protocol, licensed datasets, results from real runs only |
| 24 | interactive demo | partial | `scripts/seed_demo_store.py`, `render.yaml` | test_web | guided 12-stage demo on licensed sources |
| 25 | methodology page | partial | `templates/evidence_based_research.html`, `how_it_works.html` | test_web | methodology page matched to implemented mechanisms, verified bibliography |
| 26, 27, 28 | benchmark page, case studies, manuscript | missing | — | — | per Master |
| 29, 30 | public site, validation criteria | partial | `web/app.py` content pages | test_web | public access gate is Agent B's; `robots.txt` currently allows all (`web/app.py:744`) |
| 32, 42 | discovery workspace and UI | missing | `templates/updates.html` is watch only | — | per Master |
| 33, 52 | federated adapters, provider registry | partial | `source_registry.py`, `config/sources.yaml` | test_phase3 | registry lacks most §52 fields and all discovery providers |
| 34 | bibliographic model, deduplication | missing | `literature_watch.LiteratureCandidate` is title/authors/date/DOI/link | test_literature_watch | conservative merge tests incl. editions and preprints |
| 35 | query planner | partial | `variants.py`, `disconfirm.py` | test_llm_features | all proposed/executed queries logged |
| 36, 37, 38 | citation explorer, review, debates | missing | — | — | per Master |
| 39 | full-text acquisition | partial | `zenodo.py`, `importers.py`, `zotero_import.py` | test_phase3, test_work | DOI/OA resolution through the same approval path |
| 40 | watch enhancement | partial | `literature_watch.py`, `delivery.py`, `cli.py` | test_literature_watch, test_event_watch | A-03; author and citation watch; see conflict C-2 |
| 41 | academic exports | partial | `interchange/zotero.py`, `export.py` | test_phase3 | BibTeX, RIS, CSL JSON, CSV for literature |
| 47–49 | free-first, zero cost | partial | none enforce it | — | a request that could bill the institution is refused; concurrency test |
| 50 | BYOK academic providers | missing | `connections.py` covers model keys only | test_ocr | per-user provider keys over B's storage interface |
| 53, 54 | efficient search, degradation | missing | — | — | partial-result disclosure, circuit breaker, memory measured |
| 55–58 | modes, separation, DH coverage, settings | missing | — | — | discovery works with no LLM and no key |
| 59, 60 | tests, documents | missing | — | — | per Master |
| 61, 63, 64 | GPU and GLM integration | partial | `llm.py`, `interpreter/`, `semantic.py`, `ocr.py` | test_llm_profiles | `MODEL_CAPABILITY_MATRIX.md`; live checks NOT RUN |
| 65, 68 | model-independent workflows, provenance | partial | `llm.py`, `repo.py:502` | test_llm_features | A-05 |
| 71, 72 | inventory, capability registry | missing | `model_registry.py` reads HTR registry only | test_model_registry | capability record per profile |
| 73 | task-aware orchestration | missing | one user-selected profile for all text tasks | test_llm_profiles | task → profile map, no silent fallback |
| 74 | institutional RAG | partial | `semantic.py`, `index.py` | test_work | no hybrid ranking, no reranker, no structure-aware chunks |
| 75 | literature intelligence | missing | — | — | depends on 33, 34, 74 |
| 76 | historical documents | partial | `ocr.py`, `ocr_jobs.py` | test_ocr | handwriting accuracy not measured |
| 77 | oral history | missing | live STT only, `interpreter/speech.py` | — | stored audio, timestamps, locators, consent |
| 78 | research → teaching reuse | partial | `presentation.py`, `teaching.py` | test_presentation | A-07 |
