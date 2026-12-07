"""The store: one SQLite file, and the only code that touches it."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.resources import files
from pathlib import Path

SCHEMA_VERSION = 1


class Store:
    def __init__(self, path: Path) -> None:
        self._path = path

    def open(self) -> None:
        """Create the schema in a new store; leave an existing one as it is."""
        with self._connect() as connection:
            (version,) = connection.execute("PRAGMA user_version").fetchone()
            if version == SCHEMA_VERSION:
                return
            if version != 0:
                raise RuntimeError(
                    f"{self._path} has schema version {version}; "
                    f"this service knows version {SCHEMA_VERSION}"
                )
            if connection.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                raise RuntimeError(
                    f"{self._path} holds tables but no schema version: "
                    "it is not an AiberFinance store"
                )
            schema = files("aiberfinance").joinpath("schema.sql").read_text()
            # One transaction, so a crash never leaves a half-built store at version 0.
            connection.executescript(
                f"BEGIN; {schema} PRAGMA user_version = {SCHEMA_VERSION}; COMMIT;"
            )

    def pending_movement_ids(self) -> list[int]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id FROM movement WHERE status = 'pending' "
                "ORDER BY date, time, id"
            )
            return [movement_id for (movement_id,) in rows]

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self._path)
        try:
            # SQLite forgets this setting with every new connection.
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection
        finally:
            connection.close()
