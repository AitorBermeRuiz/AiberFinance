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
        with closing(sqlite3.connect(":memory:")) as copy:
            totals = self._copy_to(copy)
            content = copy.serialize()
        # The store is free again: the checks take longer than the copy.
        _verify(content, totals)
        return content

    def _copy_to(self, copy: sqlite3.Connection) -> list[tuple[str, int, int]]:
        """Copies the store, and gives the month totals it had at that moment."""
        with self._connect() as live:
            # One read transaction, so nothing written meanwhile sets the two apart. BEGIN
            # alone holds nothing yet: the first read does.
            live.execute("BEGIN")
            live.execute("SELECT count(*) FROM sqlite_master").fetchone()
            live.backup(copy)
            [version] = copy.execute("PRAGMA user_version").fetchone()
            if version != SCHEMA_VERSION:
                raise SnapshotFailed(
                    f"it has schema version {version}; "
                    f"this service knows version {SCHEMA_VERSION}"
                )
            return totals_of_every_month(live)


def _verify(content: bytes, totals: list[tuple[str, int, int]]) -> None:
    """Reads the bytes that will be kept, not the copy they came from."""
    with closing(sqlite3.connect(":memory:")) as kept:
        kept.deserialize(content)
        [found] = kept.execute("PRAGMA integrity_check(1)").fetchone()
        if found != "ok":
            raise SnapshotFailed(f"SQLite's integrity check says: {found}")
        if totals_of_every_month(kept) != totals:
            raise SnapshotFailed("its month totals are not the store's")
