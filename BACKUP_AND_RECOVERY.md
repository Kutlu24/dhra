# Backup and recovery

`deploy/vm/backup.sh` pauses DHRA, archives `/data`, encrypts with age recipients, writes a SHA-256 companion file and retains the configured number of copies. It checks the share mount before writing. The VM has only the public encryption key. The private recovery key and `deploy/vm/.env` require separate, controlled escrow; loss of the session secret can make stored connections unreadable.

Before relying on backups, test a restore on **isolated staging** with a synthetic or otherwise approved dataset. Confirm the checksum, decryptability, account count, source count, event-log readability, and a login and evidence search. Record recovery time and data loss; RPO and RTO are owner decisions. A checksum detects accidental damage but does not authenticate the archive's origin.

`restore.sh` stops the application, extracts beside current data, and swaps into place only after extraction succeeds. It replaces all current accounts and research data. Preserve a current snapshot before a deliberate rollback; old backups may reintroduce data already erased, so replay the erasure ledger after restoration. The script has not been exercised against the institutional VM. Recovery remains a Gate B blocker until IT witnesses and signs a rehearsal.
