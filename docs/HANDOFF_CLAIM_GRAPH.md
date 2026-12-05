# Handoff: claim graph and source criticism (2026-12-05)

## Current state

- Feature work was merged into `master` at `9ea6177396425a931b60de59f5247b07f05b602d`. Both branches were
  pushed at that commit. The local main checkout is
  `/home/kutlu/my-projects/dhra`; the feature worktree is `/home/kutlu/my-projects/dhra-claim-graph`.
- GitHub `master` and the research-storage `dhra.bundle` both reported that exact SHA on 2026-12-04. A checksum
  comparison of the tracked source export with research-storage `dhra/` returned no differences. The storage copy has
  additional local models; do not overwrite or delete them during a future sync.
- Home server container `home-server-infra-dhra-1` runs the newly built image
  `sha256:3d1b5a472aa1d8a6b4dd6c6a3d7cb92bbba66d15ab5cbdb834910173176d5fc0`. Four key source files had the
  same SHA-256 values inside the running container and local `master`: `claim_graph.py`, `methods_export.py`,
  `methods_document.py`, `web/scholarship_routes.py`. `/healthz`, `/claim-graph`, and `/criticism` returned HTTP 200.
  The prior image was tagged `dhra:pre-claim-graph-20261204` for rollback.
- Render serves `/claim-graph` and `/criticism` with the new page titles, but its *exact deployed commit has not been
  verified*. A live page proves the feature is present, not that the last methods-export fix at `9ea6177` is present.
  Runtime data and configuration differ by deployment; the comparisons above concern code.
- The browser check used a seeded local store and Chromium in light/dark themes at 1280px and 390px. Both pages and
  the SVG drawing were inspected after the page transition; no page-wide horizontal overflow was found. The SVG
  intentionally scrolls within its own region on a narrow screen.
- Tests after the final code change: 807 passed, 1 skipped, 24 browser tests deselected in the offline suite; all
  24 Playwright/axe browser tests passed. `CHANGELOG.md` was updated. The Word/HTML methods document now includes
  source criticism and link reviews. Corroboration grounds follow historical claim ties to withheld sources, as do
  link-review notes; regression tests cover this.

## Remaining work, in suggested order

1. **Confirm Render's deployed commit.** Inspect the Render deployment record for service `dhra` and compare its Git
   SHA with `9ea6177`. The public pages do not expose a build SHA. If Render is behind, trigger or diagnose the
   deployment and verify both new pages again. Record the observed SHA and time. If the dashboard cannot provide a
   SHA, state that exact parity remains unverified; do not infer it from HTTP 200 alone.
2. **Update the traceability matrix's stale browser note.** Row 4 of
   `docs/phase0/academic/TRACEABILITY_MATRIX.md` still says the graph was not viewed in a real browser. The new
   browser and axe results above supersede that sentence. Other partial criteria in rows 4 and 5 remain open.
3. **Evaluate the new academic workflow.** Have a historian review the graph and structured source criticism. Test
   AI criticism suggestions with the real institutional model when VPN access is available. Review DE/FR/IT interface
   wording with native speakers; these translations were AI drafted. Decide whether a CLI and statement-type display
   outside the graph are needed, then implement if accepted.
4. **Continue the broader partial matrix work.** Relevant gaps include claim-to-teaching/presentation transfer in the
   web UI, claim-coverage indicators, transcript correction and speaker separation, literature provider limits,
   a standard RAG comparator, and the French methodology page. The matrix is the source of truth for scope and
   acceptance criteria. Separately, consider image digest pinning, dependency hashes, and the older security
   remediation list.
5. **Keep go-live gates with their owners.** The CI image release gate is assigned to go-live testing. VM and
   institution-specific work needs the actual host and access; it was deliberately outside this merge.

## Repository rules

- Never push `dhra-security` or `dhra-coordination` to the public remote.
- Do not publish restricted security reports.

This handoff update is documentation only. The deployment checks above apply to application code at `9ea6177`;
the handoff revision itself was not deployed.
