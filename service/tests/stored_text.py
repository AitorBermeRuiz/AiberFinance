import sqlite3
from pathlib import Path

import httpx2


def assert_nowhere(text: str, answers: list[httpx2.Response], store_path: Path) -> None:
    """No answer and no stored text holds text; only card.last4 may (ADR 0009)."""
    for answer in answers:
        assert text not in answer.text
    with sqlite3.connect(store_path) as connection:
        tables = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
        for (table,) in tables:
            cursor = connection.execute(f"SELECT * FROM {table}")
            columns = [d[0] for d in cursor.description]
            for row in cursor:
                for column, value in zip(columns, row, strict=True):
                    if (table, column) != ("card", "last4") and isinstance(value, str):
                        assert text not in value, f"{table}.{column}"
