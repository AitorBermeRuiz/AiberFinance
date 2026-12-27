"""The two sides of a transfer between the owner's accounts: which movements of the other
bank a line may pair with, the savings account, and pairing them."""

import json
import sqlite3
from datetime import date
from typing import Any

from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import _rows_of


class OwnTransfersStore(StoreBase):
    def other_sides(
        self, account_id: int, amount_cents: int, day: date, *, names_owner: bool
    ) -> list[tuple[int, int, int]]:
        """The (movement id, account id, days apart) of each movement a line of this
        account may be the other side of: of another bank account, joined to a line, of
        the opposite amount, within three days of day, and neither entered, confirmed
        nor changed by the owner. A pending transfer with Inversiones proposed because
        its line named the owner; and, when this line names_owner, an expense or an
        income too, with no card nor expected refund and that no confirmed payment pays
        back."""
        with self._connect() as connection:
            return [
                (row[0], row[1], row[2])
                for row in connection.execute(
                    """
                    SELECT m.id, m.account_id,
                           CAST(abs(julianday(m.date) - julianday(:day)) AS INTEGER)
                      FROM movement m
                      JOIN account a ON a.id = m.account_id AND a.kind = 'bank'
                      LEFT JOIN movement o ON o.id = m.pair_id
                      LEFT JOIN account oa ON oa.id = o.account_id
                     WHERE m.date BETWEEN date(:day, '-3 days') AND date(:day, '+3 days')
                       AND m.account_id <> :account AND m.amount_cents = -:amount
                       AND m.source IN ('statement', 'captured')
                       AND EXISTS (SELECT 1 FROM statement_line l
                                    WHERE l.movement_id = m.id)
                       AND CASE WHEN m.pair_id IS NOT NULL
                                THEN m.status = 'pending' AND o.source = 'created'
                                 AND oa.kind = 'investments'
                                 AND EXISTS (SELECT 1 FROM proposal p
                                              WHERE p.movement_id = m.id
                                                AND p.basis = 'own_transfer')
                                ELSE :names_owner AND m.card_id IS NULL
                                 AND m.expected_refund_cents IS NULL
                                 AND NOT EXISTS (
                                     SELECT 1 FROM split s
                                       JOIN movement p ON p.id = s.movement_id
                                      WHERE s.refund_of_id = m.id
                                        AND p.status = 'confirmed') END
                       -- These log first the movement the owner acted on.
                       AND NOT EXISTS (
                           SELECT 1 FROM change_log c
                            WHERE c.action IN ('confirm', 'correct', 'transfer')
                              AND c.undone_at IS NULL
                              AND c.before_json ->> '$.movement[0].id' = m.id)
                    """,
                    {
                        "account": account_id,
                        "amount": amount_cents,
                        "day": day.isoformat(),
                        "names_owner": names_owner,
                    },
                )
            ]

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
    has its own line are the two sides of one transfer: the sides created for them go,
    the second stops being an expense, an income or savings and both are confirmed (each
    has its line). What the second was is logged in taken, for undo."""
    for table, rows in _rows_of(connection, other_id).items():
        taken[table] += rows
    for one in (movement_id, other_id):
        side = connection.execute(
            "SELECT p.* FROM movement m JOIN movement p ON p.id = m.pair_id "
            "WHERE m.id = ?",
            (one,),
        ).fetchone()
        if side is None:
            continue
        # The first's was created just now: undo has none to put back.
        if one == other_id:
            taken["movement"].append(dict(side))
        connection.execute("UPDATE movement SET pair_id = NULL WHERE id = ?", (one,))
        connection.execute("DELETE FROM movement WHERE id = ?", (side["id"],))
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
