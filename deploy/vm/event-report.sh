#!/bin/sh
# Writes the event-watch report for one account. Usage: event-report.sh username [output directory]
set -eu
cd "$(dirname "$0")"
USERNAME="$1"
OUT_DIR="${2:-$HOME/dhra-reports}"
run() { docker compose exec -T --user user dhra "$@"; }

STORE=$(run python -c '
import sys
from dhra.accounts import AccountStore
store = AccountStore("/data/accounts")
account = store.get_by_username(sys.argv[1])
sys.exit("no such account: " + sys.argv[1]) if account is None else print(store.user_store_path(account.user_id))
' "$USERNAME")

mkdir -p "$OUT_DIR"
tmp=$(mktemp "$OUT_DIR/.report.XXXXXX")
trap 'rm -f "$tmp"' EXIT
run dhra --store "$STORE" events report --check --actor weekly-timer > "$tmp"
out="$OUT_DIR/events-$(date +%F-%H%M).md"
mv "$tmp" "$out"
chmod 644 "$out"
echo "report written to $out"
