"""Refund rules waiting for their expense: paying the waiting payments back."""

import sqlite3
from datetime import datetime
from typing import Any

from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import _log_change, _rows_of
from aiberfinance.store.movements import REFUNDED


class RefundRulesStore(StoreBase):
    def pay_back_waiting(
        self, expense_id: int, *, summary: str, changed_at: datetime
    ) -> int | None:
        """Make the pending payments a refund rule for the expense's merchant matches
        (its contact in any case, its amount) the expense's refund, confirmed: the
        oldest first, dated in the 30 days up to it, while it has room. Logged for
        undo; the change id, or None when no payment was waiting."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            expense = connection.execute(
                f"SELECT -m.amount_cents - {REFUNDED} AS room FROM movement m "
                "WHERE m.id = ?",
                (expense_id,),
            ).fetchone()
            waiting = connection.execute(
                """
                SELECT p.id, p.amount_cents, r.id AS rule_id
                  FROM movement e
                  JOIN rule r ON r.kind = 'refund'
                   AND instr(casefold(e.merchant), casefold(r.refund_merchant)) > 0
                  JOIN movement p ON p.status = 'pending'
                   AND casefold(p.contact) = casefold(r.match_text)
                   AND p.amount_cents = r.amount_cents
                   AND p.date BETWEEN date(e.date, '-30 days') AND e.date
                 WHERE e.id = ?
                 ORDER BY p.date, p.time, p.id
                """,
                (expense_id,),
            ).fetchall()
            before: dict[str, list[dict[str, Any]]] = {
                "movement": [],
                "split": [],
                "proposal": [],
            }
            room = expense["room"]
            for payment in waiting:
                if payment["amount_cents"] > room:
                    break
                room -= payment["amount_cents"]
                for table, rows in _rows_of(connection, payment["id"]).items():
                    before[table] += rows
                connection.execute(
                    "DELETE FROM split WHERE movement_id = ?", (payment["id"],)
                )
                split = connection.execute(
                    "INSERT INTO split (movement_id, amount_cents, kind, refund_of_id) "
                    "VALUES (?, ?, 'refund', ?)",
                    (payment["id"], payment["amount_cents"], expense_id),
                )
                proposal = connection.execute(
                    "INSERT INTO proposal (movement_id, author, basis, rule_id, "
                    "amount_cents, kind, refund_of_id, created_at) "
                    "VALUES (?, 'code', 'rule', ?, ?, 'refund', ?, ?)",
                    (
                        payment["id"],
                        payment["rule_id"],
                        payment["amount_cents"],
                        expense_id,
                        changed_at.strftime("%Y-%m-%d %H:%M"),
                    ),
                )
                # Logged by their ids alone, undo deletes them: this change made them.
                before["split"].append({"id": split.lastrowid})
                before["proposal"].append({"id": proposal.lastrowid})
                connection.execute(
                    "UPDATE movement SET status = 'confirmed' WHERE id = ?",
                    (payment["id"],),
                )
            if not before["movement"]:
                return None
            return _log_change(connection, "rule_refund", summary, before, changed_at)
