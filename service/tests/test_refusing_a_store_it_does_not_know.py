import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aiberfinance.api import create_app


def _start(store_path: Path) -> None:
    with TestClient(create_app(store_path, capture_token="test-capture-token")):
        pass


def test_a_store_from_another_schema_version_is_refused_untouched(
    store_path: Path,
) -> None:
    with sqlite3.connect(store_path) as connection:
        # Version 1 predates AUTOINCREMENT: undoing a delete could overwrite newer rows.
        connection.execute("PRAGMA user_version = 1")
    before = store_path.read_bytes()

    with pytest.raises(RuntimeError, match="older service: it has schema version 1"):
        _start(store_path)

    assert store_path.read_bytes() == before


def test_a_database_that_is_not_a_store_is_refused_untouched(
    store_path: Path,
) -> None:
    with sqlite3.connect(store_path) as connection:
        connection.execute("CREATE TABLE notes (text TEXT)")
    before = store_path.read_bytes()

    with pytest.raises(RuntimeError, match="not an AiberFinance store"):
        _start(store_path)

    assert store_path.read_bytes() == before
