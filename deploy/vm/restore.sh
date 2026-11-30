#!/bin/sh
# REPLACES all accounts and research data on this server with the contents of a backup.
# Usage: restore.sh backup.tar.gz --yes
set -eu
if [ $# -ne 2 ] || [ "$2" != "--yes" ]; then
  echo "usage: $0 backup.tar.gz --yes   (everything currently in DHRA is deleted)" >&2
  exit 2
fi
file=$(readlink -f -- "$1")
cd "$(dirname "$0")"
# check the archive before anything is deleted
tar -tzf "$file" | grep -q '^\(\./\)\{0,1\}accounts/' || { echo "not a DHRA backup: $file" >&2; exit 1; }
docker compose stop dhra
docker compose run --rm -T --no-deps --entrypoint sh dhra -c 'find /data -mindepth 1 -delete && tar -C /data -xzf -' < "$file"
docker compose up -d
echo "restored from $file"
