# DHRA on a university VM

One Ubuntu VM runs two containers: DHRA and Caddy (HTTPS). Accounts and uploads stay on the VM's disk; a network share
receives the backups. Language models and speech-to-text run on the university GPUStack.

## Needed from IT

- SSH access with sudo
- 4 GB RAM if possible (2 GB works only with swap; not load-tested), 20 GB or more free disk
- a DNS name and a TLS certificate (the interpreter's microphone only works over HTTPS)
- outbound access to Docker Hub, the Debian and Ubuntu package servers, PyPI, huggingface.co, GitHub, the GPUStack,
  and approved event feeds; the internal profile disables Microsoft's speech service
- a network share folder for backups, with a technical account (not a personal password)

## Install

```sh
sudo apt update && sudo apt install -y docker.io docker-compose-v2 docker-buildx git cifs-utils age

# swap, if the VM has little memory
sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# Transfer the approved release bundle and its SHA-256 file through the approved research-storage channel.
cd /path/to/approved-transfer
sha256sum -c dhra.bundle.sha256
sudo git clone "$(pwd)/dhra.bundle" /opt/dhra
sudo git -C /opt/dhra bundle verify "$(pwd)/dhra.bundle"
# Check out the exact approved tag; never build an unspecified branch head.
sudo git -C /opt/dhra checkout APPROVED_TAG
cd /opt/dhra/deploy/vm
sudo cp .env.example .env && sudo chmod 600 .env && sudo mkdir -p certs secrets
sudo nano .env          # DHRA_DOMAIN, TLS_SETTING, DHRA_SESSION_SECRET, both GPUStack keys
# shared secret of the app and the document converter (PDF reading and OCR run in their own container, see below)
sudo sh -c 'umask 077; openssl rand -hex 32 > secrets/converter.token; chmod 444 secrets/converter.token'
sudo chmod 700 secrets   # the directory keeps the token away from other users; the containers run as user 1000
sudo python3 check_config.py .env --gate a
sudo docker compose up -d --build
sudo docker compose ps
sudo docker compose ps --format json   # wait for dhra to report healthy
```

Create an account from the terminal (also works while sign-up is closed):

```sh
sudo docker compose exec --user user dhra dhra user-add USERNAME
```

## Sign-in methods

**This setup admits SWITCH edu-ID only, and only current members of the University of Bern.**

Everyone can open an edu-ID account, so the sign-in alone proves nothing about university membership.
`DHRA_SWITCH_AFFILIATIONS` therefore has to be set; DHRA checks it at every sign-in against the attribute
`swissEduIDLinkedAffiliation` (current affiliations such as `staff@unibe.ch`; member, staff, student, faculty and
employee count, alumni and guests do not).

Register DHRA with SWITCH as an OpenID Connect service (through the university's IT, in the Resource Registry):

- redirect address `SITE/auth/switch/callback` (`SITE` is the value of `DHRA_PUBLIC_URL`)
- authorization code flow with PKCE
- scopes `openid email profile https://eduid.ch/scope/userinfo.read`
- attributes marked as required: `email`, `email_verified`, `swissEduIDLinkedAffiliation`

If every sign-in is refused and the log says "no affiliation was released", the attribute is missing from the
registration. Someone who leaves the university can no longer sign in. Existing sessions remain valid until their
30-day expiry unless an operator revokes them; define an offboarding procedure before admitting users.

Accounts created by an administrator (`dhra user-add`) are not subject to the affiliation check.

An account is never joined to another automatically. Connecting or removing a sign-in method happens on the "My
account" page.

The application also supports sign-up with any e-mail address, Google and Apple. Their settings in `.env` stay empty
here; filling them in admits people outside the university. Redirect addresses: `SITE/auth/google/callback`,
`SITE/auth/apple/callback`; Apple needs a paid developer membership and its key in `secrets/apple.p8`
(`sudo chown 1000 secrets/apple.p8 && sudo chmod 400 secrets/apple.p8`).

## Usage limits

Active whenever accounts are enabled; change them in `.env`. Users see their own numbers on the "My account" page.
Days are UTC days.

| Setting (`DHRA_LIMIT_...`) | Default | What it limits |
|---|---|---|
| `LLM_PER_HOUR` / `LLM_PER_DAY` | 30 / 100 | model requests per user |
| `LLM_CONCURRENT` | 2 | model calls in progress in this app process |
| `LLM_TOKEN_ESTIMATE_PER_DAY` / `LLM_TOKEN_ESTIMATE_PER_DAY_TOTAL` | 500000 / 15000000 | conservative daily reservations: UTF-8 input bytes plus requested output limit, not provider-billed tokens |
| `LLM_TOKEN_ESTIMATE_PER_PROJECT_DAY` | 1000000 | shared-project daily reservation across its members |
| `LLM_PER_DAY_TOTAL` | 3000 | model requests, everyone together |
| `LLM_INPUT_CHARS` | 120000 | text sent to a model in one request |
| `SPEECH_PER_DAY` / `SPEECH_PER_DAY_TOTAL` | 600 / 5000 | interpreter utterances and read-aloud calls |
| `CHECKS_PER_DAY` | 20 | "check now" runs per user |
| `STORAGE_MB` | 200 | uploaded files per user |
| `TEXT_MB` | 20 | extracted text, notes and history per user (search takes about 1 s at this size) |
| `SOURCES` | 500 | sources per user |
| `FREE_DISK_MB` | 5000 | nothing can be added below this much free disk |
| `NEW_ACCOUNTS_PER_DAY` | 200 | accounts created, whole installation |
| `SIGNUP_MAILS_PER_DAY` / `SIGNUP_MAILS_PER_IP_PER_DAY` | 500 / 100 | e-mail sign-up requests, together / from one address |
| `EXEMPT_EMAILS` / `EXEMPT_USERS` | empty | verified addresses / account ids without the per-user limits; installation-wide totals still apply |

**Tiers and flexibility.** The per-user numbers above are the *soft* limits of the student tier. Nothing is refused at a soft limit; refusal
comes at the hard limit. Set the tier of an account with `dhra user-tier NAME academic|student` (academic = admitted to the institution's
models). Users see their tier, their use and when the counts reset on "My account" and under the chat. Operators (`DHRA_ADMINS`) see the day's demand against the installation-wide limits, accounts per tier and the people closest to their limits on `/admin`.

| Setting (`DHRA_LIMIT_...`) | Default | What it does |
|---|---|---|
| `STUDENT_PERCENT` / `ACADEMIC_PERCENT` | 100 / 300 | a tier's share of the per-user soft limits (requests, estimated tokens, speech, checks) |
| `HARD_PERCENT` | 300 | refusal at soft limit x this / 100 |
| `SLOWDOWN_SECONDS` | 0 | past the soft limit of the day, a model request waits this long before it is sent (0 = not slowed; raise it when demand grows) |
| `QUEUE_WAIT_SECONDS` | 20 | when all model slots are busy a request waits up to this long instead of being turned away |
| `QUEUE_MAX_WAITING` | 8 | at most this many requests wait for a slot, and at most this many are slowed, at the same time; more are turned away as busy (a waiting request holds a server worker) |

Start flexible, watch the daily totals, then turn `SLOWDOWN_SECONDS` up (or the percentages down) as demand shows what the GPUs carry.

Interpreter requests that are rejected without being processed do not count. If login is not required, visitors who
are not signed in share a separate tenth of the daily totals.

Password-reset and notice mails to existing accounts have no daily budget, so strangers cannot use it up; they are
limited to a few per hour and address. When the sign-up budget is used up, the log says so.

Disk: 100 users who all fill their quota need about 22 GB. The backup script pauses the app while it copies
everything, and keeps 30 copies, so with that much data use fewer copies (`BACKUP_KEEP`) or incremental backups.

## Deleting data

Users delete single sources, all AI drafts, or their personal account workspace on the "My account" page. Shared-project contributions remain with the project pending a separate owner review; see `docs/security/DATA_LIFECYCLE_POLICY.md`. An administrator can
delete an account on request:

```sh
sudo docker compose exec --user user dhra dhra user-delete NAME-OR-EMAIL --yes
```

Deleted data stays in earlier backups until they rotate out (the newest 30 daily copies are kept). **After restoring
an older backup, repeat the deletions made since it was taken.**

## Stored personal API keys

The internal VM profile sets `DHRA_BYOK_POLICY=disabled`, so personal external model connections cannot be created or used. It also requires a separate `DHRA_CONNECTIONS_KEY` even if old encrypted connections exist. Do not reuse `DHRA_SESSION_SECRET` as this key. A policy decision is needed before enabling personal connections or adding exact hosts to `DHRA_BYOK_ALLOWED_HOSTS`.

To rotate the encryption key, stop the app and take an encrypted backup. Put the new value in `DHRA_CONNECTIONS_KEY` and the old value in `DHRA_CONNECTIONS_KEY_PREVIOUS` in the protected `.env`, then run:

```sh
sudo docker compose stop dhra
sudo docker compose run --rm --no-deps --user 1000:1000 --entrypoint python dhra scripts/rotate_connections.py /data/accounts
```

Keep the previous key until the script reports that every store was checked; then remove it and restart the app with `sudo docker compose up -d dhra`. The script never prints decrypted keys. A failed store leaves its old key usable for a later retry.

## Backups on the share

`/etc/dhra/smb.cred` (owner root, mode 600):

```
username=...
password=...
domain=...
```

Add to `/etc/fstab` (use the real server, share and folder; write a space in a name as `\040`):

```
//FILESERVER/SHARE/FOLDER  /mnt/resstore  cifs  credentials=/etc/dhra/smb.cred,vers=3.0,file_mode=0600,dir_mode=0700,nofail,_netdev  0  0
```

### Encryption key

Backups are encrypted with [age](https://age-encryption.org). The VM only gets the public key, so neither the VM nor
anyone who can read the share can open them. **Make the key pair on your own computer, not on the VM**:

```sh
age-keygen -o dhra-backup.key        # prints the public key, a line starting with age1
```

Store `dhra-backup.key` in a password manager and a second safe place. **Without it the backups cannot be restored,
and there is no way to recover it.** On the VM, put the public key (one line) into `/etc/dhra/backup-recipients.txt`;
a second line with a colleague's public key lets them restore too.

### Schedule

```sh
sudo mkdir -p /mnt/resstore && sudo mount /mnt/resstore
sudo /opt/dhra/deploy/vm/backup.sh /mnt/resstore/backups          # test once
echo '30 2 * * * root /opt/dhra/deploy/vm/backup.sh /mnt/resstore/backups >> /var/log/dhra-backup.log 2>&1' | sudo tee /etc/cron.d/dhra-backup
```

Backups contain password hashes and everything users uploaded. The app pauses for a few seconds while the copy is
made; an unencrypted copy exists on the VM's disk only during that run. The newest 30 copies are kept.

Try a restore once before relying on them. Copy the private key to the VM for it and delete it afterwards:

```sh
sudo ./restore.sh /mnt/resstore/backups/dhra-YYYY-MM-DD-HHMMSS.tar.gz.age --yes /root/dhra-backup.key   # replaces all current data
sudo rm /root/dhra-backup.key
```

## Moving data from an existing install

On the old host (container name as shown by `docker ps`):

```sh
docker exec CONTAINER tar -C /data -czf - store accounts > dhra-data.tar.gz     # unencrypted: delete it afterwards
```

Copy the file to the VM, run `sudo ./restore.sh dhra-data.tar.gz --yes`, then delete the copy. Passwords keep working.

## Weekly event report (optional)

```sh
echo '0 9 * * 1 root /opt/dhra/deploy/vm/event-report.sh USERNAME /var/lib/dhra-reports' | sudo tee /etc/cron.d/dhra-events
```

## Updating

```sh
cd /opt/dhra/deploy/vm
sudo ./backup.sh /mnt/resstore/backups
# Verify the next bundle and approved tag as in Install, then follow VM_UPGRADE_GUIDE.md.
```

The Python image uses `deploy/constraints.txt`, but base images and the Whisper model remain floating. Record the
resolved image digest and SBOM for each release; a rebuild can differ from the previous one.

Before an internal beta, fill in the SWITCH and approved TLS settings and run `sudo python3 check_config.py .env --gate b`.
The local Gate B preflight checks that configured model and speech routes stay on HTTPS `*.unibe.ch`, that
read-aloud and personal external model connections are disabled, that a separate connections key exists, that SWITCH-linked sessions expire within 24 hours, and that external provider credentials are absent. It cannot prove how the remote
gateway routes requests; the GPU owner must verify that separately.
The checker prints setting names and errors only; it does not contact SWITCH or validate model permissions.

The VM compose file disables demo seeding. `/healthz` is a minimal public liveness check; it does not prove that
accounts, storage, SWITCH, GPU services or scholarly workflows work. Run `python3 smoke.py STAGING_ORIGIN` on an
authorized staging endpoint, then the full checklist in `RELEASE_CHECKLIST.md`.

The app emits sanitized JSON security events for failed logins and rejected requests. An operator can connect the
following threshold check to the VM's approved monitoring/alerting system (exit 1 at 20 events in five minutes):

```sh
sudo docker compose logs --since 5m --no-color dhra | python3 check_security_logs.py --threshold 20
```

The summary prints counts only; the Docker JSON log driver rotates raw logs locally. Set incident contacts and
alert ownership before Gate B.

## Security notes

- The containers run with reduced rights and capped log files; the app itself runs as an unprivileged user.
  `DHRA_MEM_LIMIT` (default 3g) caps its memory.
- Rebuild on a tested release branch, record the resulting image digest, and verify the release gates before upgrade.
- Backups are encrypted (see above). Whoever holds the private key can read everything users uploaded.
- Known and accepted for now: pages allow inline scripts (no injection was found in testing); five wrong passwords lock
  that account name for 15 minutes, which anyone who knows the name can trigger (SWITCH accounts have no password);
  searches are logged even when a user's storage is full.

## Before opening it to many users or to the internet

Known gaps in the application, as of this writing:

- The limits above are per account and per installation. With open sign-up on the internet, someone can still create
  several accounts and use up the shared daily totals for everybody.
- No administrator page (accounts are managed from the terminal). E-mail sign-up, if ever switched on, cannot be
  limited to certain domains.
- The SWITCH sign-in and affiliation check have only been tested against a stand-in, not against SWITCH itself.
- Tesseract reads printed images only; a PDF without a text layer is accepted but yields no text until it is read
  on the "Read" page.
- `DHRA_MEMBERS_ONLY_MODELS=id1,id2` in `.env` reserves server models for SWITCH-connected members and
  administrators (`default` is the `DHRA_GLM_*` model). It does not cover the interpreter or embeddings. SWITCH
  connections cannot be removed by the account holder.
- Not load-tested.

Opening the VM to the internet needs the university's security check. Personal or sensitive research data needs the
university's data-protection rules to be checked first.

## The document converter

PDF reading and OCR use poppler and Tesseract, and the libraries they pull in account for about half of the application
image's known vulnerability findings. They therefore run in a container of their own (`converter`, built from
`Dockerfile.converter`): it has no published port, sits on a network with no way out that holds only the app and the
converter, keeps no data and holds no key but the shared token in `secrets/converter.token`. The app image is built with
`WITH_CONVERTERS=0`, so it carries neither program. The converter reads each document confined (Landlock, resource
ceilings, a time limit), at most `DHRA_CONVERTER_JOBS` (default 2) at a time, and answers "busy" to a further one.

Check it: `sudo docker compose ps` shows `converter` healthy; uploading a PDF and an image in the app both give text.
If the converter is stopped, PDF and image reading answer with a plain error and everything else keeps working.
