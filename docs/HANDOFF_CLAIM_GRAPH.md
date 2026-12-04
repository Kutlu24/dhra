# Handoff: claim graph and source criticism (2026-12-04)

Worktree `/home/kutlu/my-projects/dhra-claim-graph`, branch `feature/claim-graph` (pushed), based on `master`
`db83c6c`. **Not merged, not deployed.** Local main checkout, GitHub `master`, home server, research storage and the
Render demo are still at `db83c6c` (the logo on home server and Render was checked on 2026-12-04).

## Done
- Academic traceability matrix re-audited (`docs/phase0/academic/TRACEABILITY_MATRIX.md`); rows 4 and 5 updated.
- Master 4: `src/dhra/claim_graph.py`, `/claim-graph`, `/claim-graph.json`, event `edge.reviewed`.
- Master 5: `src/dhra/source_criticism.py`, `/criticism`, events `criticism.*`.
- Routes in `web/scholarship_routes.py`; texts EN/DE/FR/IT in `web/i18n_scholarship.py` (DE/FR/IT AI-drafted, not
  reviewed by native speakers); tutorial, navigation, methods export, erasure/shared export, `describe_sources` gap note.
- Security review finding fixed: `erasure.claims_touching` (claims citing a withheld source and inferences resting on
  them) now governs review notes in the methods export and blanking in the corpus export.
- Offline suite after the fix: 805 passed, 1 skipped, 22 deselected (developer host, Python 3.14).

## Open, before merging
1. Look at both pages in a real browser (light, dark, narrow screen); the SVG drawing has not been seen.
2. Browser/axe tests (deselected) not run; add `/claim-graph` and `/criticism` to `tests/acceptance/test_accessibility.py`.
3. `CHANGELOG.md` entry.
4. Check whether `methods_document.py` should show the new `source_criticism` and `edge_reviews` keys.
5. Check the other methods-export parts for inference chains (`_corroborations` looks only at `basis.items`); not
   examined.
6. `git fetch`, rebase on `origin/master` (Codex may work in parallel), merge, push.
7. Deploy: home server (this machine, container `home-server-infra-dhra-1`, tag the old image for rollback first),
   main checkout `~/my-projects/dhra`, research storage (`dhra/` and `dhra.bundle`, compare before writing), Render demo.

## Open, later
- Try AI suggestions with a real institutional model (VPN).
- Claim graph and criticism: no CLI; statement type shown on the graph only; historian review pending.
- Remaining work that needs no VM or host name: matrix rows marked partial (cross-module transfer, claim-coverage
  indicators, transcript editor and speaker separation, literature provider limits, standard RAG baseline, French
  methodology page), image digest pinning and dependency hashes, re-check of the older security remediation list.
- Not to be done now: the CI image release gate (owner: at go-live testing), anything needing the VM or the institution.

## Rules of this repository
- Never push the `dhra-security` or `dhra-coordination` branches to the public remote.
- Do not publish restricted security reports.
