# Changelog

- 2026-12-04: guided demonstration, methodology and evaluation pages (behind DHRA_PUBLIC_PAGES on the open demo), `dhra benchmark`, evaluation and publication drafts.
- 2026-12-04: bounded research runs, PROV-O, Dublin Core, ORCID; model records, task routing, hybrid candidates.

## Unreleased — security completion branch

- Added a minimal liveness endpoint and a Compose health check.
- Disabled demo seeding on the institutional VM Compose profile.
- Added a read-only staging smoke script and deployment, operations, recovery, upgrade, incident and release documentation.
- Closed self-service sign-up in the VM example; added a fail-closed configuration preflight and a pinned Python dependency SBOM.
- Tightened the internal VM preflight for model, speech and TLS routes; removed browser requests to Google Fonts and escaped unknown translation keys.
- Refreshed the local image SBOM and security evidence against the current merged source; Debian image findings remain open.

These changes have not been deployed. They do not satisfy Gate B by themselves.
