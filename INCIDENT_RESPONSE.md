# DHRA incident response draft

Status: operator draft; University of Bern IT and data protection contacts, escalation times and retention rules require approval.

1. Detect and record the time, affected environment, image digest, symptoms and reporter. Treat unauthorized account/project access, research data exposure, key exposure, unexpected GPU calls, uncontrolled billing and backup failure as urgent.
2. Notify the project owner and institutional IT/security channel using approved internal contact details. For personal data, involve the institutional data protection contact. Do not put personal data, tokens or exploit detail into a public issue.
3. Contain within authorized scope: disable access to the DHRA app, revoke affected sessions or credentials where supported, and ask service owners to cut off GPU or external integrations when needed. Preserve evidence before rotating keys unless active harm requires immediate action.
4. Preserve restricted logs, timestamps, configuration versions and image hashes. Record who accessed evidence and where it is stored. Do not copy real research data into a test environment.
5. Restore only from a verified backup after root cause and scope are understood. Re-run isolation, auth, smoke and security checks; obtain owner/IT approval before reopening.
6. Document remediation, notification decisions, recovery time and follow-up review. Legal notification duties and deadlines are determined by the institution, not by this draft.
