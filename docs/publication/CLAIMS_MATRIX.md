# Claims matrix (addendum A2-26)

Implementation statements of `MANUSCRIPT.md`. `scripts/check_claims_matrix.py` checks that every reference exists;
the test suite runs the tests. The commit is the tagged release the manuscript cites (no release is tagged yet).

| Statement | Code | Test |
|---|---|---|
| The corpus state is rebuilt from an append-only event log | `src/dhra/store/projection.py::fold` | `tests/acceptance/test_phase0.py::test_projection_rebuild_is_deterministic` |
| Evidence passages are checked verbatim against stored text | `src/dhra/repo.py::resolve` | `tests/acceptance/test_phase1.py::test_verbatim_check_raises_on_mismatch` |
| Claim status does not rise by asking again | `src/dhra/status.py::check_monotonicity` | `tests/acceptance/test_phase1.py::test_status_monotonicity_reasking_does_not_upgrade` |
| Little shared wording never makes sources independent | `src/dhra/independence.py::check_pair` | `tests/acceptance/test_addendum.py::test_a2_1_translation_never_e2_and_legacy_is_only_a_flag` |
| Erasure is recorded as a content-free exception | `src/dhra/erasure.py::erase_item` | `tests/acceptance/test_addendum.py::test_a2_15_erasure_is_recorded_without_content` |
| A run does nothing without approval | `src/dhra/agent.py::execute` | `tests/acceptance/test_agent_and_standards.py::test_nothing_runs_without_approval` |
| Claim status is carried into teaching slides | `src/dhra/claim_teaching.py::build_slides` | `tests/acceptance/test_addendum.py::test_a2_9_status_travels_into_teaching` |
| Classified material is not sent to a destination that may not have it | `src/dhra/labels.py::label_of_text` | `tests/acceptance/test_addendum.py::test_a2_12_restricted_material_does_not_reach_an_external_model` |
