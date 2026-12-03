# DHRA deployment contract

The authoritative VM commands are in `deploy/vm/README.md`. Use an approved Git bundle and an exact release tag. The VM runs one DHRA process behind Caddy; its named data volume must reside on local VM storage. Backups go to a separately mounted research-storage share. The application VM does not host an LLM.

Gate A permits baseline installation on a restricted network only. Installation is not approval for general users. Gates B–D and their evidence are tracked in `RELEASE_CHECKLIST.md`.

The `DHRA_REQUIRE_AUTH=1`, `DHRA_TRUST_PROXY=1`, `DHRA_PROXY_HOPS=1`, and `DHRA_COOKIE_SECURE=1` values are fixed in VM Compose. Set `DHRA_DOMAIN`, `DHRA_PUBLIC_URL`, `DHRA_SESSION_SECRET`, SWITCH configuration, certificate paths and approved model endpoints in the operator's `.env`. Keep `.env`, key files, and backup decryption keys outside Git. Confirm the actual outbound endpoints and network/VPN restriction with IT before launch; the restricted Phase 0 deployment inventory is a baseline audit, not an allowlist.

The container's `/healthz` check proves only that the HTTP process answers. A healthy container may still have broken storage, authentication, GPU routing or academic workflows. Run the staging smoke script and the release checklist after every install or upgrade.

Unmeasured resources: 4 GB RAM and 20 GB disk are planning inputs, not capacity validation. Record peak memory, CPU, disk and latency under a realistic pilot workload before Gate B.
