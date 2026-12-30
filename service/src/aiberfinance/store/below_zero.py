"""Keeping every category at zero or above once an expense changes: the refunds that no
longer fit go back to pending."""

import sqlite3
from datetime import datetime

from aiberfinance.store.category_room import months_below_zero
from aiberfinance.store.refund_rules import Rows, Search, search_again


def keep_above_zero(
    connection: sqlite3.Connection,
    changed_at: datetime,
    before: Rows,
    *,
    propose: Search,
    only_proposed: bool = False,
) -> None:
    """Make room in each category a change left below zero in a month. What is only
    proposed gives way first; then the refunds of the category go back to pending with a
    new proposal, as an expense's do when it is deleted. The newest first, and none once
    the rest fit. only_proposed: no confirmed one goes back. Adds to before, for undo, the rows the change had not touched yet."""
    for category, month in months_below_zero(connection):
        touched: Rows = {"movement": [], "split": [], "proposal": []}
        for payment in _refunding(connection, category, month, "pending"):
            if (category, month) not in months_below_zero(connection):
                break
            search_again(
                connection, [payment], propose, changed_at, touched, confirm_rule=False
            )
        confirmed = (
            []
            if only_proposed
            else _refunding(connection, category, month, "confirmed")
        )
        for payment in confirmed:
            if (category, month) not in months_below_zero(connection):
                break
            # Logged here: a search that ends where it was logs nothing.
            touched["movement"].append(dict(payment))
            # Its old decision should not count as confirmed contact memory.
            connection.execute(
                "UPDATE movement SET status = 'pending' WHERE id = ?", (payment["id"],)
            )
            search_again(
                connection, [payment], propose, changed_at, touched, confirm_rule=False
            )
        for table, rows in touched.items():
            logged = before.setdefault(table, [])
            known = {row["id"] for row in logged}
            for row in rows:
                if row["id"] not in known:
                    known.add(row["id"])
                    logged.append(row)


def _refunding(
    connection: sqlite3.Connection, category: int, month: str, status: str
) -> list[sqlite3.Row]:
    """The payments of that status that refund the category in the month and, of the
    pending ones, those that refund one of its expenses too; the newest first."""
    return connection.execute(
        """
        SELECT p.* FROM movement p
         WHERE p.status = :status AND EXISTS (
               SELECT 1 FROM split r
                 LEFT JOIN movement e ON e.id = r.refund_of_id
                 LEFT JOIN split of_e ON of_e.movement_id = e.id
                WHERE r.movement_id = p.id AND r.kind = 'refund'
                  AND (r.category_id = :category AND substr(p.date, 1, 7) = :month
                       OR :status = 'pending' AND of_e.category_id = :category
                          AND substr(e.date, 1, 7) = :month))
         ORDER BY p.date DESC, p.time DESC, p.id DESC
        """,
        {"category": category, "month": month, "status": status},
    ).fetchall()
