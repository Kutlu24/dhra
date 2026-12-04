# Agent B follow-up — 2026-12-04

This record describes source changes after the local `41065c9` image scan. It is not a release approval or a VM-side test.

| Area | Implemented now | Still needed for Gate B |
|---|---|---|
| Debian image findings | Restricted register with one row for each of 555 findings, including package, installed version, severity, scanner status and fix field; CI release gate fails on critical/high findings | Applicability review and remediation or approved institutional exception for each finding; scan exact approved release image |
| CI | Workflow runs offline tests, pinned-dependency audit, high-severity Python static scan, source secret scan and image scan; no raw vulnerability artifact is published | Observe actual GitHub run; image gate keeps failing on critical/high findings. An approved exception needs a separately reviewed release procedure; this workflow does not silently ignore it |
| Stored personal keys | Separate current key required by VM Gate B; temporary previous key and stopped-app rotation script; exact-host policy for personal endpoints; VM personal external model use disabled | Institution decides whether BYOK is permitted and which exact hosts; test planned key rotation and restore on staging |
| SWITCH sessions | VM profile requires renewed affiliation sign-in within 24 hours; operator sign-out and unlink already exist | Real SWITCH registration, offboarding procedure and two-user staging matrix; administrators admitted by hand remain an institutional responsibility |
| Data lifecycle | Account deletion now removes project membership in the CLI and accurately describes personal vs shared data; policy decision table written | Institution specifies classification, legal basis, retention durations, treatment of shared contributions, backup erasure and incident contacts |
| Model budgets | Conservative estimated-token reservations per user, installation and shared project; per-process concurrency slots; existing request quotas retained | GPU gateway must independently enforce actual token, project and cost budgets; load-test on 4 GB VM |
| Security events | Sanitized denial and failed-login events, plus a threshold checker for VM logs | Connect exit status to approved alerting service, assign responder and test incident drill |

The estimated-token reservation is UTF-8 input bytes plus the requested output-token ceiling. It is deliberately conservative but is **not** the provider's billable token count and does not replace GPU-side quotas. Personal BYOK use is disabled in the VM profile until a written policy exists. No automatic research-data purge is set without an institutional retention schedule.
