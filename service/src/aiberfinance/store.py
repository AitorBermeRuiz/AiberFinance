"""The store: one SQLite file, and the only code that touches it."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from importlib.resources import files
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1


class Store:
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
                raise RuntimeError(
                    f"{self._path} has schema version {version}; "
                    f"this service knows version {SCHEMA_VERSION}"
                )
            if connection.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                raise RuntimeError(
                    f"{self._path} holds tables but no schema version: "
                    "it is not an AiberFinance store"
                )
            schema = files("aiberfinance").joinpath("schema.sql").read_text("utf-8")
            startup = startup_data.read_text("utf-8") if startup_data else ""
            # One transaction, so a crash never leaves a half-built store at version 0.
            # Newlines, so a file ending in a "--" comment cannot swallow the COMMIT.
            connection.executescript(
                f"BEGIN;\n{schema}\n{startup}\n"
                f"PRAGMA user_version = {SCHEMA_VERSION};\nCOMMIT;"
            )

    def card_by_last4(self, bank: str, last4: str) -> tuple[int, int] | None:
        """The (card id, account id) of the one card of this bank ending in these
        digits; None when no card or several do, as guessing could book it to the
        wrong account."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT card.id, card.account_id FROM card "
                "JOIN account ON account.id = card.account_id "
                "WHERE account.bank = ? AND card.last4 = ? LIMIT 2",
                (bank, last4),
            ).fetchall()
            return (rows[0][0], rows[0][1]) if len(rows) == 1 else None

    def add_expense(
        self,
        *,
        account_id: int,
        card_id: int | None,
        day: date,
        time: str | None,
        amount_cents: int,
        source: str,
        merchant: str,
        category: str,
        status: str,
        created_at: datetime,
    ) -> int:
        """Store an expense: money out (amount_cents > 0) with its one split."""
        with self._connect() as connection, connection:  # the second commits both rows
            cursor = connection.execute(
                "INSERT INTO movement (account_id, date, time, amount_cents, card_id, "
                "source, merchant, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    account_id,
                    day.isoformat(),
                    time,
                    -amount_cents,
                    card_id,
                    source,
                    merchant,
                    status,
                    created_at.strftime("%Y-%m-%d %H:%M"),
                ),
            )
            movement_id = cursor.lastrowid
            assert movement_id is not None
            split = connection.execute(
                "INSERT INTO split (movement_id, amount_cents, kind, category_id) "
                "SELECT ?, ?, 'expense', id FROM category WHERE name = ?",
                (movement_id, amount_cents, category),
            )
            if split.rowcount != 1:  # raising rolls the movement back too
                raise LookupError(f"the store has no category {category!r}")
            return movement_id

    def pending_movements(self) -> list[dict[str, Any]]:
        """Pending movements, oldest first, each with its splits."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT m.id, a.name AS account, c.name AS card, m.date, m.time,
                       m.amount_cents, m.merchant,
                       (SELECT json_group_array(json_object(
                                 'amount_cents', s.amount_cents, 'kind', s.kind,
                                 'category', k.name))
                          FROM split s LEFT JOIN category k ON k.id = s.category_id
                         WHERE s.movement_id = m.id) AS splits
                  FROM movement m
                  JOIN account a ON a.id = m.account_id
                  LEFT JOIN card c ON c.id = m.card_id
                 WHERE m.status = 'pending'
                 ORDER BY m.date, m.time, m.id
                """
            )
            return [dict(row) | {"splits": json.loads(row["splits"])} for row in rows]

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self._path)
        try:
            # SQLite forgets this setting with every new connection.
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection
        finally:
            connection.close()
