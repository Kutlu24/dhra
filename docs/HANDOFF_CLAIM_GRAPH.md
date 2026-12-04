# Handoff: claim graph and source criticism (2026-12-04)

Branch `feature/claim-graph` (from `master` `db83c6c`). **Not merged, not deployed.**

## Done
- Academic traceability matrix re-audited (`docs/phase0/academic/TRACEABILITY_MATRIX.md`); rows 4 and 5 updated.
- Master 4: `src/dhra/claim_graph.py`, `/claim-graph`, `/claim-graph.json`, event `edge.reviewed`.
- Master 5: `src/dhra/source_criticism.py`, `/criticism`, events `criticism.*`.
- Routes in `web/scholarship_routes.py`; texts EN/DE/FR/IT in `web/i18n_scholarship.py`; tutorial, navigation, methods
  export, erasure/shared export, `describe_sources` gap note.
- Offline suite on this branch: 804 passed, 1 skipped, 22 deselected (developer host, Python 3.14).

## Open
1. Look at both pages in a real browser (light, dark, narrow screen); the SVG drawing has not been seen.
2. Browser/axe tests (deselected) not run; add `/claim-graph` and `/criticism` to `test_accessibility.py`.
3. `CHANGELOG.md` entry.
4. Try AI suggestions with a real institutional model (VPN).
5. Check that `methods_document.py` needs the two new methods-export keys.
6. Rebase on `origin/master`, merge, then deploy: home server, main checkout, research storage, Render demo.
