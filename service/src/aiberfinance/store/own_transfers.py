"""Where a line naming the owner transfers to: the other bank's line it pairs with, or
the savings account."""

import json
import sqlite3
from datetime import date
from typing import Any

from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import _rows_of


class OwnTransfersStore(StoreBase):
    def unpaired_line_movement(
        self, account_id: int, amount_cents: int, day: date
    ) -> tuple[int, int] | None:
        """The (movement id, account id) of the movement of another bank account that
        is joined to a line, is of the opposite amount, within three days of day, and is
        no transfer side, card purchase nor expected refund, and nothing pays back or
        is proposed as paying back; the nearest. None when there is none."""
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT m.id, m.account_id FROM movement m
                  JOIN account a ON a.id = m.account_id AND a.kind = 'bank'
                 WHERE m.account_id <> :account AND m.amount_cents = -:amount
                   AND m.pair_id IS NULL AND m.card_id IS NULL
                   AND m.expected_refund_cents IS NULL
                   AND abs(julianday(m.date) - julianday(:day)) <= 3
                   AND EXISTS (SELECT 1 FROM statement_line l WHERE l.movement_id = m.id)
                   AND NOT EXISTS (SELECT 1 FROM split s WHERE s.refund_of_id = m.id)
                   AND NOT EXISTS (SELECT 1 FROM proposal p WHERE p.refund_of_id = m.id)
                 ORDER BY abs(julianday(m.date) - julianday(:day)), m.id LIMIT 1
                """,
                {"account": account_id, "amount": amount_cents, "day": day.isoformat()},
            ).fetchone()
            return (row[0], row[1]) if row else None

    def savings_account(self) -> int | None:
        """The one Inversiones account; None when none or several are."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id FROM account WHERE kind = 'investments' LIMIT 2"
            ).fetchall()
            return int(rows[0][0]) if len(rows) == 1 else None


def _pair_with_existing(
    connection: sqlite3.Connection,
    movement_id: int,
    other_id: int,
    taken: dict[str, list[dict[str, Any]]],
) -> None:
    """The line's movement, proposed as a transfer, and a movement of the other bank that
    has its own line are the two sides of one transfer: the side created for the first
    goes, the second stops being an expense or an income and both are confirmed (each has
    its line). What the second was is logged in taken, for undo."""
    for table, rows in _rows_of(connection, other_id).items():
        taken[table] += rows
    (side,) = connection.execute(
        "SELECT pair_id FROM movement WHERE id = ?", (movement_id,)
    ).fetchone()
    connection.execute(
        "UPDATE movement SET pair_id = NULL WHERE id = ?", (movement_id,)
    )
    connection.execute("DELETE FROM movement WHERE id = ?", (side,))
    connection.execute("DELETE FROM split WHERE movement_id = ?", (other_id,))
    connection.execute("DELETE FROM proposal WHERE movement_id = ?", (other_id,))
    connection.execute(
        "UPDATE movement SET pair_id = ?, status = 'confirmed' WHERE id = ?",
        (other_id, movement_id),
    )
    connection.execute(
        "UPDATE movement SET pair_id = ?, status = 'confirmed' WHERE id = ?",
        (movement_id, other_id),
    )


def _settle_transfers(
    connection: sqlite3.Connection,
    movement_ids: list[int],
    taken: dict[str, list[dict[str, Any]]],
) -> None:
    """Confirm the transfers of these movements whose two sides both have a line: the
    statements settle what a notice cannot say. Each side as it was goes in taken."""
    sides = connection.execute(
        """
        SELECT m.id, m.pair_id FROM movement m JOIN movement p ON p.id = m.pair_id
         WHERE m.id IN (SELECT value FROM json_each(?))
           AND 'pending' IN (m.status, p.status)
           AND EXISTS (SELECT 1 FROM statement_line l WHERE l.movement_id = m.id)
           AND EXISTS (SELECT 1 FROM statement_line l WHERE l.movement_id = p.id)
        """,
        (json.dumps(movement_ids),),
    ).fetchall()
    for pair in sides:
        for side in pair:
            taken["movement"].append(
                dict(
                    connection.execute(
                        "SELECT * FROM movement WHERE id = ?", (side,)
                    ).fetchone()
                )
            )
            connection.execute(
                "UPDATE movement SET status = 'confirmed' WHERE id = ?", (side,)
            )
