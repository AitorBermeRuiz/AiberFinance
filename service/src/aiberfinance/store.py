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
        return self._movements("m.status = 'pending'", ())

    def movement(self, movement_id: int) -> dict[str, Any] | None:
        """One movement with its splits, as pending_movements gives them; None when
        there is no such movement."""
        found = self._movements("m.id = ?", (movement_id,))
        return found[0] if found else None

    def confirm(
        self, movement_id: int, *, summary: str, changed_at: datetime
    ) -> int | None:
        """Confirm a pending movement and log the change for undo; the change id, or
        None when the movement is not pending."""
        with self._connect() as connection, connection:  # the second commits both
            connection.row_factory = sqlite3.Row
            # Updating first takes the write lock, so nothing changes it in between.
            updated = connection.execute(
                "UPDATE movement SET status = 'confirmed' "
                "WHERE id = ? AND status = 'pending'",
                (movement_id,),
            )
            if updated.rowcount == 0:
                return None
            row = connection.execute(
                "SELECT * FROM movement WHERE id = ?", (movement_id,)
            ).fetchone()
            before = {"movement": [dict(row) | {"status": "pending"}]}
            cursor = connection.execute(
                "INSERT INTO change_log (changed_at, action, summary, before_json) "
                "VALUES (?, 'confirm', ?, ?)",
                (changed_at.strftime("%Y-%m-%d %H:%M"), summary, json.dumps(before)),
            )
            return cursor.lastrowid

    def spent_by_category(self, month: str) -> list[dict[str, Any]]:
        """Every expense category with the sum of its expense splits dated in this
        month ('YYYY-MM'), pending or confirmed; Otros last."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            # A correlated sum: a join would let splits of other months in.
            rows = connection.execute(
                """
                SELECT c.name AS category,
                       (SELECT ifnull(sum(s.amount_cents), 0)
                          FROM split s JOIN movement m ON m.id = s.movement_id
                         WHERE s.category_id = c.id AND s.kind = 'expense'
                           AND substr(m.date, 1, 7) = :month) AS spent_cents
                  FROM category c
                 WHERE c.kind = 'expense'
                 ORDER BY c.permanent, c.name
                """,
                {"month": month},
            )
            return [dict(row) for row in rows]

    def _movements(self, where: str, params: tuple[Any, ...]) -> list[dict[str, Any]]:
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                f"""
                SELECT m.id, a.name AS account, c.name AS card, m.date, m.time,
                       m.amount_cents, m.merchant, m.status,
                       (SELECT json_group_array(json_object(
                                 'amount_cents', s.amount_cents, 'kind', s.kind,
                                 'category', k.name))
                          FROM split s LEFT JOIN category k ON k.id = s.category_id
                         WHERE s.movement_id = m.id) AS splits
                  FROM movement m
                  JOIN account a ON a.id = m.account_id
                  LEFT JOIN card c ON c.id = m.card_id
                 WHERE {where}
                 ORDER BY m.date, m.time, m.id
                """,  # where is always a literal from this class, never input
                params,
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
