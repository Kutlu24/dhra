# VM upgrade and rollback

1. Record owner/IT approval, exact source commit, bundle SHA-256, previous and proposed image digests, schema/event changes, and a maintenance window. Do not upgrade production from a floating branch.
2. On isolated staging, verify the Git bundle and approved tag, build the image, generate its SBOM, run the offline suite, staging smoke and full Gate B checks. Rehearse restore and rollback against a copy of the data.
3. On the VM, make an encrypted backup and verify its checksum and decryptability in staging. Keep the previous image and configuration. Check free disk for both data copies plus image layers.
4. Install the approved bundle/tag, build or load the tested image, start Compose, then check container health, logs, authentication, tenant isolation, model routing, the four modules and exports. Record evidence in `RELEASE_CHECKLIST.md`.
5. On critical failure, stop access, capture sanitized diagnostics, restore the previous image and configuration. Restore the pre-upgrade backup only if the event/schema compatibility analysis requires it; this discards later writes and must be announced. Repeat smoke and recovery checks.

`deploy/vm/README.md` has the installation commands. There is no automated migration or proven reversible rollback for every event type. A release with new event types must document its own compatibility decision before Gate B.
