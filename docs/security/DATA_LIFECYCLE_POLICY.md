# Data lifecycle controls for an internal DHRA pilot

This is an implementation record, not a University of Bern data-protection approval. The institution must assign data classification, legal basis, retention periods and deletion responsibilities before admitting research data.

## Enforced behaviour

- The VM profile closes self-service sign-up and personal external model connections. A separate `DHRA_CONNECTIONS_KEY` encrypts any previously stored keys; planned rotation uses the temporary previous key and `scripts/rotate_connections.py` while the app is stopped.
- A SWITCH-linked session on the VM expires for DHRA access after at most 86,400 seconds. The person must sign in again so current affiliation is checked. This bounds stale membership; it does not provide continuous revocation from SWITCH. Operators can revoke all sessions immediately with `dhra user-sign-out` and remove an identity with `dhra user-unlink`.
- Account deletion removes the account's personal workspace and membership in shared projects. Content contributed to a shared project remains in that project until the project owner separately erases it or the project is closed. The account UI and operator command must say this plainly.
- Source erasure removes the source and linked claims in the live store. Earlier encrypted backups remain until their configured rotation; a restore must replay later erasures before users regain access.
- No automatic deletion of research collections is enabled without an approved retention schedule. Automatic deletion could destroy material that must be preserved.

## Decisions needed before Gate B

| Decision | Current safe handling | Institution/owner decision |
|---|---|---|
| Classification of uploads, transcripts and model prompts | Treat as restricted research data; internal VM profile blocks personal external model routes | Confirm classes and permitted outbound destinations |
| Personal account and shared-project retention | User-initiated deletion; no unapproved automatic purge | Set legal basis, retention clock, owner responsibility and appeal/hold process |
| Contributions after a member leaves | Remove membership; retain shared content with project | Decide whether to erase, anonymize, transfer or retain each contribution class |
| Backups after erasure | Encrypted rotated copies; replay erasures after restore | Approve maximum backup age and exceptional purge procedure |
| Incident contacts and breach response | Draft runbook only | Name contacts, notification deadlines and sign-off authority |

The VM deployment should not be marked Gate B PASS until these decisions are recorded and the real staging deletion/restore paths are tested.
