# DHRA release gates — evidence ledger

Assessed 2026-12-03 on a local integration branch based on `86953fe`. This is a draft, not a release sign-off. `PASS` applies only to the stated local check; blank sign-off means none. Change the commit, environment, date and evidence for each future candidate. The detailed Phase 0 security baseline is held in restricted local records; its `a39dfb8` statuses are historical.

| Gate | Check | Status | Evidence / next action | Owner / sign-off |
|---|---|---|---|---|
| A | VM, DNS, TLS, VPN restriction provisioned | BLOCKED | IT confirmation and external network check required | IT / — |
| A | Approved bundle, SHA-256, tag and install | NOT RUN | `deploy/vm/README.md` procedure drafted; verify on VM | IT + maintainer / — |
| A | Image build and container health | PASS (local rehearsal only) | 2026-12-04 local fresh build, network-isolated app check and synthetic Compose/Caddy health; `docs/security/PRE_VM_VERIFICATION.md`. Real VM still NOT RUN | maintainer / — |
| A | No general user launch | BLOCKED | owner/IT policy confirmation | owner + IT / — |
| B | Auth, current affiliation, account offboarding, project isolation | NOT RUN | Local revocation and 24-hour SWITCH-linked session cap added; real SWITCH and two-user staging matrix still required | maintainer + IT / — |
| B | Approved internal GPU routing; external denial; no silent fallback | NOT RUN | configure approved IDs and run gateway-side tests | owner + GPU owner / — |
| B | Four modules, free literature search, evidence and citation integrity | NOT RUN | run acceptance and user journeys on release image | academic lead / — |
| B | Zero paid academic API spend, BYOK and quota isolation | NOT RUN | VM profile disables personal external model use; separate key, rotation, estimated-token/project reservations and concurrency slots added. Test actual gateway costs, routing and budgets | owner + maintainer / — |
| B | Offline security regression suite | PASS (GitHub image test) | GitHub Actions run `47288220546` on `41d08f0`: 709 passed, 1 skipped, 21 deselected inside the built Python 3.11 image, 2026-12-04. Exact future release image still needs its own check | maintainer / — |
| B | Automated CI security controls | PARTIAL (image gate FAIL) | Run `47288220546`: source audit, static scan and secret scan passed; image build and tests passed; release image gate failed as designed on 1 critical and 92 high findings. Later workflow cleanup at `3d27df0` removes unused source-job parser packages | maintainer / — |
| B | Staging smoke, TLS, upload, exports, backup/restore, rollback | NOT RUN | `deploy/vm/smoke.py` covers only three anonymous GETs; full rehearsal required | IT + maintainer / — |
| B | Authorized vulnerability assessment and independent manual pentest/retest | BLOCKED | written authorization and qualified tester required | owner + IT / — |
| B | SBOM, image/dependency/secret scans, approved risks | FAIL (local and CI image) | 558 Debian findings individually indexed in restricted register for current local image; all applicability and risk dispositions pending. GitHub run `47288220546` reported 1 critical and 92 high findings across OS and Python metadata; release gate failed. Rescan exact candidate after source changes. See `docs/security/AGENT_B_FOLLOWUP_2026-12-04.md` | maintainer + IT / — |
| B | RAM/CPU/disk and concurrency on actual 4 GB VM | BLOCKED | VM allocation and synthetic pilot workload required | IT + maintainer / — |
| B | Incident contacts, data protection, retention and sign-off | BLOCKED | Sanitized security events and threshold checker added; lifecycle decisions in `docs/security/DATA_LIFECYCLE_POLICY.md`. Contact, retention, alert ownership and institutional sign-off pending | owner + institution / — |
| C | External DNS/identity/privacy/cost/security approvals | BLOCKED | Gate B and written external-access approval | owner + IT / — |
| C | Public demo, methodology, real benchmark, cases, manuscript | NOT RUN | academic deliverables and review required | academic lead / — |
| D | External institutional GPU authorization, gateway enforcement and retest | BLOCKED | separately approved; default disabled | GPU owner + IT / — |

**No release candidate or production deployment is authorized by this ledger.** For each executed check, attach a dated report with commit, image digest, environment, expected and actual result, tester and approver. Tests that have not run remain `NOT RUN`.
