# Known limitations (2026-12-03)

- Institutional VM, SWITCH integration, GPU gateway, capacity and recovery have not been verified here. No institutional or public launch gate is passed.
- The 2026-12-03 local security review in `docs/DHRA_HANDOFF.md` was a self-assessment. An authorized independent or institutionally approved penetration test and retest remain outstanding.
- The health endpoint is liveness only. Smoke automation does not authenticate or exercise scholarly workflows.
- Model and data-boundary policy depends on operator configuration; restricted research material needs an approved classification and egress policy. External GPU access is disabled unless separately authorized and implemented.
- Container base images and the baked Whisper model are not digest pinned. Local Python and image SBOMs and scans exist, but the image scan has unresolved OS findings. No signed release provenance has been produced.
- Session, backup, project erasure and credential policy decisions in `coordination/OWNER_DECISIONS.md` remain open. That coordination file is in a separate local worktree and is not part of a public release.

2026-12-04 follow-up: the internal VM profile now bounds SWITCH-linked sessions to 24 hours and disables personal external model connections; stored keys have an explicit rotation path. These source controls are not a real SWITCH or GPU gateway test. Estimated-token and project budgets are reservations in this app, not actual provider billing; the GPU gateway still needs its own limits. Security events are summarized in local logs but no institutional alert destination is connected. Research-data retention and the fate of contributions to shared projects remain policy decisions; see `docs/security/DATA_LIFECYCLE_POLICY.md`. The image finding register contains 555 pending Debian rows and no approved risk exceptions.

## Checks on model answers (2026-12-24)

- The checks see form, not meaning. An invented statement with a valid place, or beside a real quotation that has nothing to do with it, passes without a mark (`eval/mutation/README.md`). No mark is not a confirmation.
- Hints on numbers, names and denials compare words. Number words are read in English, German, French and Italian (compound numbers only in English); names are not compared in German; denials only where passage and statement share a language.
- What the model says it cannot answer is shown as its own remark and is not checked. A statement hidden there gets no mark of its own.
- The second reading is a model's opinion. How many errors it finds has not been measured.
