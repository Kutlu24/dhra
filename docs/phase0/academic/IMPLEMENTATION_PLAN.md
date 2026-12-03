# Implementation plan (nothing here is authorised yet)

Complexity: S (days), M (1–2 weeks), L (longer). Estimates are judgement, not measurement.

## Recommended first milestone: M1 "evidence status is trustworthy"

| Step | Change | Files | Acceptance test | Size |
|---|---|---|---|---|
| 1 | Independence path takes contradicting and negating locators; contested stays E4 | `repo.py` assess_claim_with_independence, `web/app.py:1244`, `cli.py` check | web and repo test: contradicting + independence → E4, locators stored | S |
| 2 | Below-threshold pairs → UNDETERMINED; INDEPENDENT only with recorded positive grounds (researcher assertion event) | `independence.py`, `repo.py`, `status.py`, claim templates | translation/paraphrase pair never E2 without assertion; reprint-family fixture still 7 witnesses with assertions; existing claims fall visibly | M |
| 3 | Researcher confirms cluster representative before exclusions | `repo.py`, `web/app.py`, templates | no exclusion without confirmation; one-step reversal | M |
| 4 | Literature Watch through registry, limiter and `tool.invoked`; stop on quota response | `literature_watch.py`, `config/sources.yaml`, `methods_export.py` | queries appear in methods statement; limit blocks; no key needed | S |
| 5 | Model provenance in methods statement | `llm.py`, `repo.py`, `methods_export.py` | export holds profile, model, prompt hash, parameters, no secrets | S |

Reuse: event log, `check_monotonicity`, `RateLimiter`, `source_registry`, export round trip.
Risks: step 2 changes research results and needs a new event type (shared interface, B's approval) and owner
approval; `RateLimiter` is per process and in memory, so a shared quota needs B's design.

## Later milestones

| M | Content | Main new/changed files | Depends on | Size |
|---|---|---|---|---|
| M2 | provider registry fields, adapters (Crossref, OpenAlex, DataCite), bibliographic model, conservative dedup, zero-cost gate | `source_registry.py`, new `discovery/` | C-1, B quota interface | L |
| M3 | discovery UI, collections, exports (BibTeX, RIS, CSL, CSV) | `web/`, `interchange/` | M2 | M |
| M4 | citation explorer, screening and review workspace | `discovery/`, `web/` | M2 | L |
| M5 | status carried into teaching and presentation; cross-module transfer | `presentation.py`, `teaching.py` | M1 | M |
| M6 | capability records, task routing, hybrid candidates + reranker (candidate channel only) | `llm.py`, `semantic.py` | B authorization | L |
| M7 | demo, methodology, benchmark protocol, case studies, manuscript | `docs/`, templates | M1; real data | L |
| M8 | audio documents with timestamp locators | new, `models.py` | consent and data rules from B | L |

## Owner decisions required

1. Approve M1, including that some existing E2 claims will fall.
2. Resolve C-1 and C-2 (`BUILD_SPEC_CONFLICTS.md`).
3. Which accounts and keys the institution will register (OpenAlex, mail address for polite pools).
4. Whether Semantic Scholar's licence terms are acceptable for a shared institutional service.
5. Narrow the Gate B core: suggested M1–M3 plus M5.
