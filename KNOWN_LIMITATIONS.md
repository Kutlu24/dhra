# Known limitations (2026-12-03)

- Institutional VM, SWITCH integration, GPU gateway, capacity and recovery have not been verified here. No institutional or public launch gate is passed.
- The 2026-12-03 local security review in `docs/DHRA_HANDOFF.md` was a self-assessment. An authorized independent or institutionally approved penetration test and retest remain outstanding.
- The health endpoint is liveness only. Smoke automation does not authenticate or exercise scholarly workflows.
- Model and data-boundary policy depends on operator configuration; restricted research material needs an approved classification and egress policy. External GPU access is disabled unless separately authorized and implemented.
- Container base images and the baked Whisper model are not digest pinned. `deploy/constraints.txt` constrains Python packages, but a release artifact SBOM, vulnerability scan and signed provenance have not been produced.
- Session, backup, project erasure and credential policy decisions in `coordination/OWNER_DECISIONS.md` remain open. That coordination file is in a separate local worktree and is not part of a public release.
