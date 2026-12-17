"""Undo deletes and puts back rows of the undoable tables (`UNDOABLE_TABLES` in
store/changes.py). A table outside them that points at one of them would be left pointing
at a row an undo took away, or would block the undo: so it must be undoable too. A new
table that breaks this fails here, in seconds, rather than in a `make hunt` run."""

import sqlite3
from contextlib import closing
from importlib.resources import files

from aiberfinance.store.changes import UNDOABLE_TABLES

# Tables that may point at an undoable one without being undoable: they only keep it in use,
# and undoing the creation of an account or card that anything points at is refused.
KEEPS_IN_USE = {"advance_notice": {"account"}}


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
    assert {
        table: undoable - KEEPS_IN_USE.get(table, set())
        for table, undoable in pointing.items()
        if undoable - KEEPS_IN_USE.get(table, set())
    } == {}
