# DHRA on a university VM

One Ubuntu VM runs two containers: DHRA and Caddy (HTTPS). Accounts and uploads stay on the VM's disk; a network share
receives the backups. Language models and speech-to-text run on the university GPUStack.

## Needed from IT

- SSH access with sudo
- 4 GB RAM if possible (2 GB works only with swap; not load-tested), 20 GB or more free disk
- a DNS name and a TLS certificate (the interpreter's microphone only works over HTTPS)
- outbound access to Docker Hub, the Debian and Ubuntu package servers, PyPI, huggingface.co, GitHub, the GPUStack,
  the event feeds, and Microsoft's speech service
- a network share folder for backups, with a technical account (not a personal password)

## Install

```sh
sudo apt update && sudo apt install -y docker.io docker-compose-v2 docker-buildx git cifs-utils

# swap, if the VM has little memory
sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

sudo git clone https://github.com/Kutlu24/dhra.git /opt/dhra
cd /opt/dhra/deploy/vm
sudo cp .env.example .env && sudo chmod 600 .env && sudo mkdir -p certs
sudo nano .env          # DHRA_DOMAIN, TLS_SETTING, DHRA_SESSION_SECRET, both GPUStack keys
sudo docker compose up -d --build
sudo docker compose ps
```

Create an account from the terminal (also works while sign-up is closed):

```sh
sudo docker compose exec --user user dhra dhra user-add USERNAME
```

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

```sh
sudo mkdir -p /mnt/resstore && sudo mount /mnt/resstore
sudo /opt/dhra/deploy/vm/backup.sh          # test once
echo '30 2 * * * root /opt/dhra/deploy/vm/backup.sh >> /var/log/dhra-backup.log 2>&1' | sudo tee /etc/cron.d/dhra-backup
```

Backups contain password hashes and everything users uploaded: restrict who can read that folder. The app pauses for a
few seconds while the copy is made. The newest 30 copies are kept. Try a restore once before relying on them:

```sh
sudo ./restore.sh /mnt/resstore/dhra-YYYY-MM-DD-HHMMSS.tar.gz --yes     # replaces all current data
```

## Moving data from an existing install

On the old host (container name as shown by `docker ps`):

```sh
docker exec CONTAINER tar -C /data -czf - store accounts > dhra-data.tar.gz
```

Copy the file to the VM, run `sudo ./restore.sh dhra-data.tar.gz --yes`, then delete the copy. Passwords keep working.

## Weekly event report (optional)

```sh
echo '0 9 * * 1 root /opt/dhra/deploy/vm/event-report.sh USERNAME /var/lib/dhra-reports' | sudo tee /etc/cron.d/dhra-events
```

## Updating

```sh
cd /opt/dhra && sudo ./deploy/vm/backup.sh && sudo git pull && cd deploy/vm && sudo docker compose up -d --build
```

Python dependencies are not pinned, so a rebuild can pull newer versions: check the site afterwards
(`sudo docker compose logs --tail 50 dhra`).

## Before opening it to many users

Known gaps in the application, as of this writing:

- With `DHRA_SIGNUP=open`, anyone who can reach the site can register; there is no e-mail or university login check.
- Simultaneous sign-ups with the same user name can all succeed, leaving only the newest one usable.
- No password change or reset, no account deletion, no deleting of uploaded sources, no administrator page.
- No per-user storage quota, and no limit on how often a user can call the language models.
- Image upload fails (no OCR engine in the image); a PDF without a text layer is accepted but yields no text.

Personal or sensitive research data needs the university's data-protection rules to be checked first.
