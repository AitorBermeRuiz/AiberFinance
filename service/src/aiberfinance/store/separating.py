"""Separating a wrong join: the movement as it was before its statement line joined it,
and the line a movement of its own."""

import json
import sqlite3
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any

from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import _log_change
from aiberfinance.store.statements import (
    LineProposed,
    PairLines,
    _create_all,
    _first_of_each,
    _pairs,
)

if TYPE_CHECKING:
    from aiberfinance.store import Store
    from aiberfinance.store.refund_rules import Search


class SeparatingStore(StoreBase):
    def joined_line(self, movement_id: int) -> dict[str, Any] | None:
        """The statement line joined to the movement, with the bank of its file; None
        when no line is."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                "SELECT l.*, t.definition ->> 'bank' AS bank FROM statement_line l "
                "JOIN statement s ON s.id = l.statement_id "
                "JOIN statement_template t ON t.id = s.template_id "
                "WHERE l.movement_id = ?",
                (movement_id,),
            ).fetchone()
            return dict(row) if row else None

    def separate(
        self,
        movement_id: int,
        line: dict[str, Any],
        *,
        summary: str,
        changed_at: datetime,
        pair: PairLines,
        propose: "Callable[[Store, dict[str, Any]], LineProposed]",
        propose_payment: "Search",
        dry_run: bool = False,
    ) -> tuple[int, int] | None:
        """Undo the join of the movement and its line: the movement gets back its date
        and texts as they were before it, and its notice's amount if the line corrected
        it; the line brings a movement of its own, as import_statement's do. line: as
        import_statement takes them, with its id. The change's id and the new
        movement's, or None when the line is no longer joined to the movement."""
        # Here, not above: below_zero reads the Store this module is part of.
        from aiberfinance.store.below_zero import keep_above_zero

        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            movement = connection.execute(
                "SELECT m.* FROM movement m JOIN statement_line l "
                "ON l.movement_id = m.id WHERE m.id = ? AND l.id = ?",
                (movement_id, line["id"]),
            ).fetchone()
            if movement is None:
                return None
            joined_line = connection.execute(
                "SELECT * FROM statement_line WHERE id = ?", (line["id"],)
            ).fetchone()
            splits = connection.execute(
                "SELECT * FROM split WHERE movement_id = ?", (movement_id,)
            ).fetchall()
            # Nothing the API offers edits a movement's date or texts, so they still
            # are what the join made of them.
            was = _joined_as(connection, movement_id, line["id"]) or dict(movement)
            notice = movement["notice_amount_cents"] or movement["amount_cents"]
            connection.execute(
                "UPDATE movement SET date = ?, merchant = ?, contact = ?, memo = ?, "
                "amount_cents = ?, notice_amount_cents = NULL WHERE id = ?",
                (
                    was["date"],
                    was["merchant"],
                    was["contact"],
                    was["memo"],
                    notice,
                    movement_id,
                ),
            )
            if movement["notice_amount_cents"] is not None:
                # Only a card purchase is corrected, and an expense has one split.
                connection.execute(
                    "UPDATE split SET amount_cents = ? WHERE movement_id = ?",
                    (abs(notice), movement_id),
                )
            connection.execute(
                "UPDATE statement_line SET movement_id = NULL WHERE id = ?",
                (line["id"],),
            )
            searched: dict[str, list[dict[str, Any]]] = {
                "movement": [],
                "split": [],
                "proposal": [],
            }
            (created,) = _create_all(
                connection,
                [(line["id"], line)],
                pair,
                propose,
                propose_payment,
                searched,
                changed_at,
            )
            keep_above_zero(connection, changed_at, searched, propose=propose_payment)
            created_sides = [m for (m,) in _pairs(connection, [created])]
            before = _first_of_each(
                {
                    "movement": [{"id": m} for m in [created, *created_sides]]
                    + [dict(movement)],
                    "split": [dict(s) for s in splits],
                    "statement_line": [dict(joined_line)],
                },
                {
                    table: [r for r in rows if r.get("movement_id") != created]
                    for table, rows in searched.items()
                },
            )
            change_id = _log_change(connection, "unjoin", summary, before, changed_at)
            if dry_run:
                connection.rollback()
            return change_id, created


def _joined_as(
    connection: sqlite3.Connection, movement_id: int, line_id: int
) -> dict[str, Any] | None:
    """The movement as it was before the line joined it: the first change, not undone,
    that logged the line and the whole movement, which is the one that joined them."""
    found = connection.execute(
        """
        SELECT m.value FROM change_log c,
               json_each(c.before_json, '$.movement') m,
               json_each(c.before_json, '$.statement_line') l
         WHERE c.undone_at IS NULL
           AND m.value ->> 'id' = :movement AND m.value ->> 'date' IS NOT NULL
           AND l.value ->> 'id' = :line
         ORDER BY c.id LIMIT 1
        """,
        {"movement": movement_id, "line": line_id},
    ).fetchone()
    return json.loads(found[0]) if found else None
