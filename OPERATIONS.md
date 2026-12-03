# DHRA operator runbook

## Daily checks

From `deploy/vm/`, inspect `docker compose ps`, `docker compose logs --tail 100 dhra caddy`, free disk, certificate expiry, and the most recent encrypted backup and `.sha256` file. Investigate unhealthy or restarted containers, repeated 5xx responses, failed backups, and an unexpectedly full volume. Keep logs and any report containing user data in restricted storage.

`python3 smoke.py STAGING_ORIGIN` makes three read-only GET requests. It is a small deployment signal and does not replace authenticated, academic or recovery checks. Record commit, image digest, environment, date, expected and actual results in the release checklist.

## Incident

Follow `INCIDENT_RESPONSE.md`. The operator can stop application access with `docker compose stop dhra`, but must coordinate with IT before changing firewall, DNS, GPU or shared infrastructure. Preserve relevant logs and image digest without copying secrets into a public issue.

## Changes

Use `VM_UPGRADE_GUIDE.md`. Any changed event schema or encryption key needs a migration and rollback decision. Never restore a backup over live data without preserving the current state and following the recovery runbook.
