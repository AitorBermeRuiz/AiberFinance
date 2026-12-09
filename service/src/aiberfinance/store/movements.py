"""Movements with their splits and proposals: writing one, reading them."""

import json
import sqlite3
from datetime import date, datetime
from typing import Any, Literal

from aiberfinance.store.base import StoreBase


class MovementsStore(StoreBase):
    def add_movement(
        self,
        *,
        account_id: int,
        card_id: int | None,
        day: date,
        time: str | None,
        amount_cents: int,
        source: str,
        merchant: str | None = None,
        contact: str | None = None,
        memo: str | None = None,
        category: str,
        basis: str | None,
        status: str,
        created_at: datetime,
    ) -> int:
        """Store a movement with its one split: an expense in an expense category when
        money goes out (amount_cents < 0), an income in an income category when it
        comes in. basis says why the code proposed that category, and the split is
        logged as its proposal; None for history entered without one."""
        kind = "expense" if amount_cents < 0 else "income"
        with self._connect() as connection, connection:  # the second commits both rows
            cursor = connection.execute(
                "INSERT INTO movement (account_id, date, time, amount_cents, card_id, "
                "source, merchant, contact, memo, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    account_id,
                    day.isoformat(),
                    time,
                    amount_cents,
                    card_id,
                    source,
                    merchant,
                    contact,
                    memo,
                    status,
                    created_at.strftime("%Y-%m-%d %H:%M"),
                ),
            )
            movement_id = cursor.lastrowid
            assert movement_id is not None
            split = connection.execute(
                "INSERT INTO split (movement_id, amount_cents, kind, category_id) "
                "SELECT ?, ?, ?, id FROM category WHERE name = ? AND kind = ?",
                (movement_id, abs(amount_cents), kind, category, kind),
            )
            if split.rowcount != 1:  # raising rolls the movement back too
                raise LookupError(f"the store has no {kind} category {category!r}")
            if basis is not None:
                connection.execute(
                    "INSERT INTO proposal (movement_id, author, basis, amount_cents, "
                    "kind, category_id, created_at) "
                    "SELECT movement_id, 'code', ?, amount_cents, kind, category_id, ? "
                    "FROM split WHERE id = ?",
                    (basis, created_at.strftime("%Y-%m-%d %H:%M"), split.lastrowid),
                )
            return movement_id

    def pending_movements(self) -> list[dict[str, Any]]:
        """Pending movements, oldest first, each with its splits."""
        return self._movements("m.status = 'pending'", ())

    def movement(self, movement_id: int) -> dict[str, Any] | None:
        """One movement with its splits, as pending_movements gives them; None when
        there is no such movement."""
        found = self._movements("m.id = ?", (movement_id,))
        return found[0] if found else None

    def confirmed_expense_texts(
        self, column: Literal["merchant", "memo"]
    ) -> list[tuple[str, str]]:
        """(text, category) of every confirmed expense with a text in that column, the
        latest first."""
        if column not in ("merchant", "memo"):  # spliced into SQL
            raise ValueError(f"no movement text {column!r}")
        with self._connect() as connection:
            return connection.execute(
                f"""
                SELECT m.{column}, k.name
                  FROM movement m
                  JOIN split s ON s.movement_id = m.id AND s.kind = 'expense'
                  JOIN category k ON k.id = s.category_id
                 WHERE m.status = 'confirmed' AND m.{column} IS NOT NULL
                 -- Within a day, the last entered: not every movement has a time.
                 ORDER BY m.date DESC, m.id DESC
                """
            ).fetchall()

    def _movements(self, where: str, params: tuple[Any, ...]) -> list[dict[str, Any]]:
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                f"""
                SELECT m.id, a.name AS account, c.name AS card, m.date, m.time,
                       m.amount_cents, m.merchant, m.contact, m.memo, m.status, m.note,
                       (SELECT json_group_array(json_object(
                                 'amount_cents', s.amount_cents, 'kind', s.kind,
                                 'category', k.name))
                          FROM split s LEFT JOIN category k ON k.id = s.category_id
                         WHERE s.movement_id = m.id) AS splits,
                       (SELECT json_object('basis', p.basis, 'category', k.name)
                          FROM proposal p LEFT JOIN category k ON k.id = p.category_id
                         WHERE p.movement_id = m.id AND p.author = 'code'
                         ORDER BY p.id DESC LIMIT 1) AS proposal
                  FROM movement m
                  JOIN account a ON a.id = m.account_id
                  LEFT JOIN card c ON c.id = m.card_id
                 WHERE {where}
                 ORDER BY m.date, m.time, m.id
                """,  # where is always a literal from this class, never input
                params,
            )
            return [
                dict(row)
                | {
                    "splits": json.loads(row["splits"]),
                    "proposal": row["proposal"] and json.loads(row["proposal"]),
                }
                for row in rows
            ]
