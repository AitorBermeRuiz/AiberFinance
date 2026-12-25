"""The store's file: its schema, and the connection every query opens."""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.resources import files
from pathlib import Path

SCHEMA_VERSION = 3
# The SHA-256 of schema.sql followed by built_in.sql at that version. A store keeps the
# schema and built-in rows it was created with, so a change to either needs a new version;
# a test holds the two together.
SCHEMA_SHA256 = "b2cb51782891f6fa977ea93c645339a4492b140ed41a5c72b61a1e3b3a0b51f7"


# The income category whose every income carries an asset (glossary: Rentas). Owner's
# start-up data names it, not the schema, so it is kept fixed in code (no rename, no
# retiring). shortcut: Rentas is found by name, until a category flag in the schema.
RENTAS = "Rentas"


def store_path_from_env() -> Path:
    """AIBERFINANCE_STORE, the path of the store's file."""
    return Path(os.environ.get("AIBERFINANCE_STORE", "aiberfinance.db"))


@contextmanager
def held(path: Path) -> Iterator[None]:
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


class StoreBase:
    def __init__(self, path: Path) -> None:
        self._path = path

    def open(self, startup_data: Path | None = None) -> None:
        """Create the schema in a new store, with its start-up data if given; leave an
        existing one as it is."""
        with self._connect() as connection:
            (version,) = connection.execute("PRAGMA user_version").fetchone()
            if version == SCHEMA_VERSION:
                return
            if version != 0:
                older = "an older" if version < SCHEMA_VERSION else "a newer"
                raise RuntimeError(
                    f"{self._path} is from {older} service: it has schema version {version}; "
                    f"this service knows version {SCHEMA_VERSION}"
                )
            if connection.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                raise RuntimeError(
                    f"{self._path} holds tables but no schema version: "
                    "it is not an AiberFinance store"
                )
            package = files("aiberfinance")
            schema = package.joinpath("schema.sql").read_text("utf-8")
            built_in = package.joinpath("built_in.sql").read_text("utf-8")
            startup = startup_data.read_text("utf-8") if startup_data else ""
            # One transaction, so a crash never leaves a half-built store at version 0.
            # Newlines, so a file ending in a "--" comment cannot swallow the COMMIT.
            connection.executescript(
                f"BEGIN;\n{schema}\n{built_in}\n{startup}\n"
                f"PRAGMA user_version = {SCHEMA_VERSION};\nCOMMIT;"
            )

    def _open_file(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = self._open_file()
        try:
            # SQLite forgets this setting with every new connection.
            connection.execute("PRAGMA foreign_keys = ON")
            # SQLite's lower() knows ASCII only: rules compare texts in any case.
            connection.create_function(
                "casefold", 1, lambda text: text and text.casefold(), deterministic=True
            )
            yield connection
        finally:
            connection.close()
