"""Rewrap stored user API keys after changing DHRA_CONNECTIONS_KEY.

Stop the web app and take an encrypted backup first. Set the new key in
DHRA_CONNECTIONS_KEY and the old one in DHRA_CONNECTIONS_KEY_PREVIOUS. This
script never prints either key or decrypted values. Once all stores pass,
remove the previous key from the environment.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from dhra.accounts import AccountStore
from dhra.connections import ConnectionStore, master_key, previous_master_key
from dhra.ocr import OCRError


def rotate(accounts_dir: Path) -> tuple[int, int]:
    current = master_key(accounts_dir)
    previous = previous_master_key()
    if not current or not previous or current == previous:
        raise ValueError("distinct current and previous connection keys are required")
    accounts = AccountStore(accounts_dir)
    stores = 0
    changed = 0
    for account in accounts.accounts():
        root = accounts.user_store_path(account.user_id)
        if not (root / "connections.json").exists():
            continue
        stores += 1
        store = ConnectionStore(root, current, (previous, os.environ.get("DHRA_SESSION_SECRET", ""),
                                                  os.environ.get("DHRA_SESSION_SECRET_PREVIOUS", "")))
        changed += store.rotate_all()
    return stores, changed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("accounts_dir", type=Path)
    args = parser.parse_args()
    try:
        stores, changed = rotate(args.accounts_dir)
    except (OSError, ValueError, KeyError, OCRError) as exc:
        print(f"rotation stopped: {type(exc).__name__}; keep the previous key available and inspect the store")
        return 1
    print(f"rotation complete: {stores} stores checked, {changed} stored keys rewrapped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
