#!/bin/sh
# Backs up accounts and research data to a mounted share and keeps the newest copies.
# Usage: backup.sh [target directory]      BACKUP_MOUNT= (empty) skips the "is the share mounted" check.
set -eu
cd "$(dirname "$0")"
MOUNT="${BACKUP_MOUNT-/mnt/resstore}"
DEST="${1:-/mnt/resstore}"
KEEP="${BACKUP_KEEP:-30}"

# never write "backups" onto the VM's own disk because the share silently failed to mount
if [ -n "$MOUNT" ] && ! mountpoint -q "$MOUNT"; then
  echo "$MOUNT is not mounted; no backup written" >&2
  exit 1
fi
mkdir -p "$DEST"
tmp=$(mktemp)
paused=
cleanup() {
  [ -z "$paused" ] || docker compose unpause dhra >/dev/null
  rm -f "$tmp"
}
trap cleanup EXIT
trap 'exit 1' INT TERM

docker compose pause dhra >/dev/null   # a few seconds without writes, so the copy is consistent
paused=1
docker compose run --rm -T --no-deps --entrypoint tar dhra -C /data -czf - . > "$tmp"
docker compose unpause dhra >/dev/null
paused=

gzip -t "$tmp"
out="$DEST/dhra-$(date +%F-%H%M%S).tar.gz"
cp "$tmp" "$out.part"
mv "$out.part" "$out"
ls -1 "$DEST"/dhra-*.tar.gz | sort -r | tail -n +"$((KEEP + 1))" | while IFS= read -r old; do rm -f -- "$old"; done
echo "backup written to $out"
