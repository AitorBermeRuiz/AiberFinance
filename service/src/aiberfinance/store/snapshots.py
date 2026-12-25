"""A verified copy of the whole store, for the backups."""

import sqlite3
from contextlib import closing

from aiberfinance.store.base import SCHEMA_VERSION, StoreBase
from aiberfinance.store.budget import totals_of_every_month


class SnapshotFailed(Exception):
    """The copy is not one to go back to: what is wrong with it."""


class SnapshotsStore(StoreBase):
    def snapshot(self) -> bytes:
        """The store's file as it is at this moment, once it passes the checks. It never
        touches the disk: whoever asks for it encrypts it first."""
        # Connecting to a path with no file would create an empty one there.
        if not self._path.exists():
            raise SnapshotFailed(f"there is no store at {self._path}")
        with self._connect() as live, closing(sqlite3.connect(":memory:")) as copy:
            # One read transaction, so nothing written meanwhile sets the two apart.
            live.execute("BEGIN")
            live.backup(copy)
            content = copy.serialize()
            _verify(content, live)
            return content


def _verify(content: bytes, live: sqlite3.Connection) -> None:
    """Reads the bytes that will be kept, not the copy they came from."""
    with closing(in_memory(content)) as kept:
        check(kept)
        if totals_of_every_month(kept) != totals_of_every_month(live):
            raise SnapshotFailed("its month totals are not the store's")


def in_memory(content: bytes) -> sqlite3.Connection:
    """The store file these bytes are, opened without writing it to the disk."""
    connection = sqlite3.connect(":memory:")
    connection.deserialize(content)
    return connection


def check(copy: sqlite3.Connection) -> None:
    """Refuses a copy this service could not run on: another schema version, or damaged."""
    [version] = copy.execute("PRAGMA user_version").fetchone()
    if version != SCHEMA_VERSION:
        raise SnapshotFailed(
            f"it has schema version {version}; "
            f"this service knows version {SCHEMA_VERSION}"
        )
    [found] = copy.execute("PRAGMA integrity_check(1)").fetchone()
    if found != "ok":
        raise SnapshotFailed(f"SQLite's integrity check says: {found}")
