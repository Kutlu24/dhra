#!/bin/sh
# REPLACES all accounts and research data on this server with the contents of a backup.
# Usage: restore.sh backup.tar.gz.age --yes /path/to/private-key
#        restore.sh backup.tar.gz --yes            (an unencrypted copy)
set -eu
usage() {
  echo "usage: $0 backup.tar.gz[.age] --yes [private key file]   (everything currently in DHRA is deleted)" >&2
  exit 2
}
[ $# -ge 2 ] && [ $# -le 3 ] && [ "$2" = "--yes" ] || usage
file=$(readlink -f -- "$1")
key=
[ $# -lt 3 ] || key=$(readlink -f -- "$3")
cd "$(dirname "$0")"
if [ -f "$file.sha256" ]; then  # catches a damaged or truncated copy; it does not prove who wrote it
  expected=$(cut -d' ' -f1 < "$file.sha256")
  [ "$(sha256sum < "$file" | cut -d' ' -f1)" = "$expected" ] || { echo "checksum does not match: $file" >&2; exit 1; }
fi

plain=
trap '[ -z "$plain" ] || rm -f "$plain"' EXIT
trap 'exit 1' INT TERM
case "$file" in
  *.age)
    [ -n "$key" ] || { echo "this backup is encrypted: name the private key file" >&2; exit 2; }
    command -v age >/dev/null || { echo "age is not installed (apt install age)" >&2; exit 1; }
    umask 077
    plain=$(mktemp)
    age -d -i "$key" -o "$plain.new" "$file" || { rm -f "$plain.new"; echo "could not decrypt: wrong key or damaged file" >&2; exit 1; }
    mv "$plain.new" "$plain"
    source=$plain
    ;;
  *) source=$file ;;
esac

# check the archive before anything is deleted
tar -tzf "$source" >/dev/null 2>&1 && tar -tzf "$source" | grep -q '^\(\./\)\{0,1\}accounts/' || { echo "not a DHRA backup: $file" >&2; exit 1; }
docker compose stop dhra
# unpack beside the current data first: if that fails (damaged archive, full disk), nothing is lost
unpack='set -e
rm -rf /data/.restoring
mkdir /data/.restoring
tar -C /data/.restoring -xzf - || { rm -rf /data/.restoring; exit 1; }
find /data -mindepth 1 -maxdepth 1 ! -name .restoring -exec rm -rf {} +
find /data/.restoring -mindepth 1 -maxdepth 1 -exec mv {} /data/ \;
rmdir /data/.restoring'
if ! docker compose run --rm -T --no-deps --entrypoint sh dhra -c "$unpack" < "$source"; then
  docker compose up -d
  echo "restore failed (is there room for a second copy of the data?); check the site before using it" >&2
  exit 1
fi
docker compose up -d
echo "restored from $file"
