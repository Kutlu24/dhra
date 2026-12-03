# Addendum v2 (A2-1 … A2-29): Phase 0 audit

Code audited: `origin/master` `ca77485` (the addendum reviewed `52f0a12`). Date: 2026-12-04.
No production code was changed.

Method: module reading and text search; reproductions in `repro_a2.py`; fresh virtualenv (Python 3.14.7,
unpinned dependencies, `openai` 3.63.0): `pytest -m "not e2e"` gave **661 passed, 1 failed, 1 skipped,
11 deselected**. The 11 e2e tests were not run. "missing" means not found by reading and search.

## Ordered first (addendum section VIII)

| ID | P | Status | Evidence | Gap |
|---|---|---|---|---|
| A2-1 | P0 | partial (core fixed) | `independence.check_pair` returns UNDETERMINED below threshold; E2 needs `independence.asserted` (`repo.py:438-535`). Reproduced: EN/DE pair gives undetermined, claim E5 | no `DHRA_INDEPENDENCE_RULE=legacy` baseline; methods export does not state the grounds of an E2; old E2 claims are flagged (`claims_needing_reassessment`) but a fall is recorded only on reassessment. Distinct-provenance route not built (addendum accepts either route) |
| A2-6 | P0 | missing | only `repo.claims_needing_reassessment` (E2 without a standing judgement). Reproduced: after excluding the only supporting item the claim stays E5, nothing flagged | `needs_review` for exclude/restore/re-transcribe/erase, dependants, resolution event |
| A2-11 | P0 | partial | `interpreter/config.py:51` fallback false by default; `translate.py:124-129`, `speech.py:91`; `deploy/vm/.env.example:75`, `check_config.py:52` | provider used is discarded (`translate.py:150`) and not shown; read-aloud (edge-tts, external) stays on in the VM example; no test of the stated "no request leaves" criterion for all paths verified |
| A2-14 | P0 | partial | failure reproduced: `test_interpreter_gpustack.py::test_unreachable_gateway_is_skipped_for_a_while`; `deploy/constraints.txt` pins versions for the image (no hashes) | fix the test double; CI that installs from pins and runs tests (`.github/workflows` has only the desktop build) |
| A2-22 | P0 | missing | no `docs/adr/` | ADR with mapping table |
| A2-23 | P0 | missing (behaviour largely present) | `evidence.search` is literal and locator-bound | ADR; channel named in rationale strings |

## Others

| ID | P | Status | Evidence | Gap |
|---|---|---|---|---|
| A2-2 | P1 | missing | `independence.py` does not use `semantic` | candidate pairs, model and index version |
| A2-3 | P2 | missing | signals are `shared_error`, `shared_phrasing` only | signals 3-5 |
| A2-4 | P2 | missing | reproduced: "reports" counted as a shared rare token (`COMMON_WORDS` has "report", not "reports") | versioned frequency lexicons, proper-noun handling |
| A2-5 | P1 | partial | `descent.proposed`, `confirm_descent_cluster`, nothing excluded before confirmation | default is lowest id without rationale (`repo.py:468`); one-action change not verified |
| A2-7 | P2 | missing | `Status.INFERRED` exists without premise list | premises, chain limit, weakest-premise rule |
| A2-8 | P1 | missing | reproduced: German and French denials pass `lint_e6_text` | DE/FR(/other) patterns; certainty linter |
| A2-9 | P1 | partial | excerpts get claim marks (`citations.claim_marks`, `presentation.excerpt_marks`) | claim-based mode, status-preservation rule, simplification note |
| A2-10 | P0 | missing | `web/app.py:1637` rubric route uses whatever profile is selected | institutional-only gate, notice, template, retention |
| A2-12 | P1 | missing | related only: `redistributable`, members-only models, `location` on `model.invoked` | labels, propagation, enforcement, restricted zones |
| A2-13 | P1 | partial | `llm.DATA_RULE`, `as_material`; `test_hardening_round_two.py` | multilingual fixtures, outcome tests, draft warning, MCP coverage |
| A2-15 | P1 | partial | `erasure.py` removes citing claims, writes `item.erased` | methods export does not mention erasure; no affected-claim count; reconstruction with tombstone untested |
| A2-16 | P2 | partial | `llm.log_and_complete`: prompt hash, parameters, profile, location | template version, response hash, label, latency; OCR producer not checked |
| A2-17 | P0 (Paper I) | missing | `tests/fixtures/phase2_fixtures.py`, `reprint_family` only | generator, datasets, metrics, `eval/independence/`; needs owner's domain annotations |
| A2-18 | P1 | missing | none | needs relevance judgements |
| A2-19 | P1 | missing | none | blocked for participants until ethics determination |
| A2-20 | P1 | missing | `test_llm_profiles.py` covers configuration only | conformance and property tests, rejection share |
| A2-21 | P2 | missing | none | metrics and warning |
| A2-24 | P1 | partial | `discovery/__init__.py` states metadata is not evidence | design notes and provenance test |
| A2-25 | P1 | partial | claims need a locator into a representation; discovery kept apart | literature-claim label; abstract-as-locator rule not enforced by a test |
| A2-26 | P2 | missing | no `CLAIMS_MATRIX.md` | needs manuscripts |
| A2-27 | P2 | missing | no `AI_ASSISTANCE.md` | owner review of scope |
| A2-28 | P3 | missing | no `CITATION.cff`, `codemeta.json` | |
| A2-29 | P3 | open | fetched 2026-12-04: dhra.onrender.com/robots.txt is `Disallow: /`; code (`web/app.py:806`) and `test_web.py:490` say allow | cause and deployed build not verified; owner chooses policy |

## Conflicts and decisions for the owner

1. The Agent B prompt (v2) says the addendum is not part of its task; A2-11, A2-13, A2-14 touch B's areas.
2. A2-15 touches the open deletion question (`coordination/OWNER_DECISIONS.md` item 6).
3. A2-11.1 "institutional or local only" against read-aloud through edge-tts (item 4 there).
4. A2-8 needs the research languages named; A2-17.2/3 need a licensed benchmark and historian annotations.
5. A2-29: allow or disallow crawling of the public demo.

## Recommended first milestone (after approval)

A2-14, then A2-6, A2-10, the rest of A2-1 and A2-11, and the two ADRs (A2-22, A2-23).
