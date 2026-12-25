"""Puts a decrypted backup, read from the standard input, in the place of the store. The
service must be stopped: docs/backups.md has the steps around this one.

python -m aiberfinance.backups.restore < restored.db
"""

import os
import sys
from datetime import datetime
from pathlib import Path

from aiberfinance.capture.notice_reader import MADRID
from aiberfinance.store.base import store_path_from_env
from aiberfinance.store.decrypted import DecryptedBackup

# The store and what SQLite may leave beside it: a journal of the old store would be
# written over the restored one.
_FILES = ("", "-journal", "-wal", "-shm")


def restore(content: bytes, store: Path, now: datetime) -> Path | None:
    """The folder that keeps the files it replaced, None when there were none. A content
    that is not a whole store this service can run on raises, and nothing changes."""
    DecryptedBackup(content)
    partial = store.with_name(f".{store.name}.partial")
    try:
        with partial.open("wb") as file:
            partial.chmod(0o600)
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        old = [p for s in _FILES if (p := store.with_name(store.name + s)).exists()]
        kept = store.with_name(f"replaced-{now:%Y%m%dT%H%M%S}") if old else None
        if kept:
            kept.mkdir(mode=0o700)
            for path in old:
                (kept / path.name).hardlink_to(path)
            for path in old:
                if path != store:
                    path.unlink()
        # In one step, so a restore that is cut never leaves the service without a store:
        # it would start a new, empty one.
        partial.replace(store)
    finally:
        partial.unlink(missing_ok=True)
    return kept


def main() -> None:
    store = store_path_from_env()
    try:
        kept = restore(sys.stdin.buffer.read(), store, datetime.now(MADRID))
    except Exception as error:
        sys.exit(f"The backup was not restored: {error}")
    print(f"The backup is now the store at {store}.")
    if kept:
        print(f"The store it replaced is in {kept}.")


if __name__ == "__main__":
    main()
