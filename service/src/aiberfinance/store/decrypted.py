"""A decrypted backup, read as the store it is a copy of. Apart from the package's
__init__, whose Store it extends."""

import sqlite3
from contextlib import closing
from pathlib import Path

from aiberfinance.store import Store
from aiberfinance.store.budget import totals_of_every_month
from aiberfinance.store.snapshots import SnapshotFailed, check, in_memory


class DecryptedBackup(Store):
    """Only in memory: the owner's data never touches the disk unencrypted, so there is
    nothing to delete, however the program ends. Each query opens the backup as it was
    taken: a change made here is lost."""

    def __init__(self, content: bytes) -> None:
        """Raises SnapshotFailed when it is not a store this version can read."""
        super().__init__(Path(":memory:"))
        self._content = content
        try:
            with closing(self._open_file()) as connection:
                check(connection)
                totals_of_every_month(
                    connection
                )  # another program's file has no such tables
                # The integrity check reads what a cut takes off the last page as zeros.
                [pages] = connection.execute("PRAGMA page_count").fetchone()
                [page_size] = connection.execute("PRAGMA page_size").fetchone()
                if len(content) != pages * page_size:
                    raise SnapshotFailed("it is not whole: its last bytes are missing")
        except sqlite3.DatabaseError as error:
            raise SnapshotFailed(f"SQLite cannot read it: {error}") from None

    def _open_file(self) -> sqlite3.Connection:
        return in_memory(self._content)
