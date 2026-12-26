"""Puts a decrypted backup in the place of the store's file."""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from aiberfinance.store.decrypted import DecryptedBackup


def replace_store(content: bytes, store: Path, now: datetime) -> Path | None:
    """The folder that keeps the store it replaced, None when there was none. A content
    that is not a whole store this service can run on raises, and nothing changes."""
    DecryptedBackup(content)
    store = store.resolve()  # the file itself, when the path is a link to it
    # Whatever is written here ends in .db, which git ignores.
    partial = store.with_name(f".restored-{store.name}")
    # Left beside the restored store, SQLite would write it over it.
    journal = store.with_name(f"{store.name}-journal")
    try:
        with partial.open("wb") as file:
            partial.chmod(0o600)
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        with _held(store):
            old = [path for path in (store, journal) if path.exists()]
            kept = store.with_name(f"replaced-{now:%Y%m%dT%H%M%S}") if old else None
            if kept:
                kept.mkdir(mode=0o700)
                for path in old:
                    (kept / path.name).hardlink_to(path)
                # One that holding the store did not use up is of no use to it.
                journal.unlink(missing_ok=True)
            # In one step, so a restore that is cut never leaves the service without a
            # store: it would start a new, empty one.
            partial.replace(store)
    finally:
        partial.unlink(missing_ok=True)
    return kept


@contextmanager
def _held(path: Path) -> Iterator[None]:
    """Holds a store's file, so that it can be replaced: nobody writes to it meanwhile,
    and what a killed service left half written is first undone. A file SQLite cannot
    read is left as it is: it may be the reason to replace it."""
    if not path.exists():
        yield  # connecting would create it
        return
    connection = sqlite3.connect(path)
    try:
        try:
            connection.execute("BEGIN EXCLUSIVE")
        except sqlite3.DatabaseError as error:
            code = error.sqlite_errorcode & 0xFF  # the rest of it is a detail
            if code == sqlite3.SQLITE_BUSY:
                raise RuntimeError(
                    f"{path} is being written: stop the service first"
                ) from None
            if code not in (sqlite3.SQLITE_NOTADB, sqlite3.SQLITE_CORRUPT):
                raise
        yield
    finally:
        connection.close()
