#!/bin/sh
# Backs up accounts and research data to a mounted share, encrypted, and keeps the newest copies.
# Usage: backup.sh [target directory]      BACKUP_MOUNT= (empty) skips the "is the share mounted" check.
#
# Encryption uses "age" with public keys only: this server can write backups but cannot read them. Put the public
# key(s), one "age1..." line each, into $BACKUP_RECIPIENTS. BACKUP_PLAINTEXT=1 writes unencrypted copies instead.
set -eu
cd "$(dirname "$0")"
MOUNT="${BACKUP_MOUNT-/mnt/resstore}"
DEST="${1:-/mnt/resstore}"
KEEP="${BACKUP_KEEP:-30}"
RECIPIENTS="${BACKUP_RECIPIENTS:-/etc/dhra/backup-recipients.txt}"

if [ "${BACKUP_PLAINTEXT:-}" != 1 ]; then
  # never fall back to readable copies because the key file is missing
  command -v age >/dev/null || { echo "age is not installed (apt install age); no backup written" >&2; exit 1; }
  grep -q '^age1' "$RECIPIENTS" 2>/dev/null || { echo "no public key in $RECIPIENTS; no backup written" >&2; exit 1; }
fi

# never write "backups" onto the VM's own disk because the share silently failed to mount
if [ -n "$MOUNT" ] && ! mountpoint -q "$MOUNT"; then
  echo "$MOUNT is not mounted; no backup written" >&2
  exit 1
fi
mkdir -p "$DEST"
umask 077
tmp=$(mktemp)
paused=
cleanup() {
  [ -z "$paused" ] || docker compose unpause dhra >/dev/null
  rm -f "$tmp" "$tmp.age"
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
if [ "${BACKUP_PLAINTEXT:-}" != 1 ]; then
  age -R "$RECIPIENTS" -o "$tmp.age" "$tmp"
  mv "$tmp.age" "$tmp"
  out="$out.age"
fi
cp "$tmp" "$out.part"
mv "$out.part" "$out"
(cd "$DEST" && sha256sum "$(basename "$out")" > "$(basename "$out").sha256")
ls -1 "$DEST"/dhra-*.tar.gz "$DEST"/dhra-*.tar.gz.age 2>/dev/null | sort -r | tail -n +"$((KEEP + 1))" | while IFS= read -r old; do rm -f -- "$old" "$old.sha256"; done
echo "backup written to $out"
