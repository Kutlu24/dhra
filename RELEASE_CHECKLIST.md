# DHRA release gates — evidence ledger

Assessed 2026-12-03 on a local integration branch based on `86953fe`. This is a draft, not a release sign-off. `PASS` applies only to the stated local check; blank sign-off means none. Change the commit, environment, date and evidence for each future candidate. The detailed Phase 0 security baseline is held in restricted local records; its `a39dfb8` statuses are historical.

| Gate | Check | Status | Evidence / next action | Owner / sign-off |
|---|---|---|---|---|
| A | VM, DNS, TLS, VPN restriction provisioned | BLOCKED | IT confirmation and external network check required | IT / — |
| A | Approved bundle, SHA-256, tag and install | NOT RUN | `deploy/vm/README.md` procedure drafted; verify on VM | IT + maintainer / — |
| A | Image build and container health | PASS (local rehearsal only) | 2026-12-04 local fresh build, network-isolated app check and synthetic Compose/Caddy health; `docs/security/PRE_VM_VERIFICATION.md`. Real VM still NOT RUN | maintainer / — |
| A | No general user launch | BLOCKED | owner/IT policy confirmation | owner + IT / — |
| B | Auth, current affiliation, account offboarding, project isolation | NOT RUN | local regressions exist; real SWITCH and two-user staging matrix required | maintainer + IT / — |
| B | Approved internal GPU routing; external denial; no silent fallback | NOT RUN | configure approved IDs and run gateway-side tests | owner + GPU owner / — |
| B | Four modules, free literature search, evidence and citation integrity | NOT RUN | run acceptance and user journeys on release image | academic lead / — |
| B | Zero paid academic API spend, BYOK and quota isolation | NOT RUN | audit outbound calls and concurrent budgets | owner + maintainer / — |
| B | Offline security regression suite | PASS (local source only) | 669 passed, 1 skipped, 11 e2e deselected on security branch rebased onto `db6cfdb`, Python 3.14.7, 2026-12-04; repeat on exact release image | maintainer / — |
| B | Staging smoke, TLS, upload, exports, backup/restore, rollback | NOT RUN | `deploy/vm/smoke.py` covers only three anonymous GETs; full rehearsal required | IT + maintainer / — |
| B | Authorized vulnerability assessment and independent manual pentest/retest | BLOCKED | written authorization and qualified tester required | owner + IT / — |
| B | SBOM, image/dependency/secret scans, approved risks | FAIL (local image) | Refreshed 301-component image SBOM and image scan on merged source; 79 pinned Python dependencies audited, zero known vulnerabilities; source secret scan zero. Debian OS findings remain unresolved; restricted triage and institutional risk decision needed. See `docs/security/PRE_VM_VERIFICATION.md` | maintainer + IT / — |
| B | RAM/CPU/disk and concurrency on actual 4 GB VM | BLOCKED | VM allocation and synthetic pilot workload required | IT + maintainer / — |
| B | Incident contacts, data protection, retention and sign-off | BLOCKED | `INCIDENT_RESPONSE.md` is a draft | owner + institution / — |
| C | External DNS/identity/privacy/cost/security approvals | BLOCKED | Gate B and written external-access approval | owner + IT / — |
| C | Public demo, methodology, real benchmark, cases, manuscript | NOT RUN | academic deliverables and review required | academic lead / — |
| D | External institutional GPU authorization, gateway enforcement and retest | BLOCKED | separately approved; default disabled | GPU owner + IT / — |

**No release candidate or production deployment is authorized by this ledger.** For each executed check, attach a dated report with commit, image digest, environment, expected and actual result, tester and approver. Tests that have not run remain `NOT RUN`.
