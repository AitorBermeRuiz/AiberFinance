"""Undo deletes and puts back rows of the undoable tables (`UNDOABLE_TABLES` in
store/changes.py). A table outside them that points at one of them would be left pointing
at a row an undo took away, or would block the undo: so it must be undoable too. A new
table that breaks this fails here, in seconds, rather than in a `make hunt` run."""

import sqlite3
from contextlib import closing
from importlib.resources import files

from aiberfinance.store.changes import UNDOABLE_TABLES


def test_every_table_that_points_at_an_undoable_table_is_undoable_too() -> None:
    schema = files("aiberfinance").joinpath("schema.sql").read_text("utf-8")
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.executescript(schema)
        tables = {
            name
            for (name,) in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        pointing = {
            table: {
                row[2]
                for row in connection.execute(f"PRAGMA foreign_key_list({table})")
            }
            & UNDOABLE_TABLES
            for table in tables - UNDOABLE_TABLES
        }

    assert tables >= UNDOABLE_TABLES
    assert {table: undoable for table, undoable in pointing.items() if undoable} == {}
