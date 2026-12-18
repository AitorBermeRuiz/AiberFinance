"""Advance notices: charges the bank announces before making them. Not movements."""

import sqlite3
from datetime import date, datetime
from typing import Any

from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import _log_change

_COLUMNS = (
    "SELECT n.id, a.name AS account, n.issuer, n.amount_cents, n.due_date, "
    "n.ignored_at IS NOT NULL AS ignored "
    "FROM advance_notice n JOIN account a ON a.id = n.account_id"
)


class AdvanceNoticesStore(StoreBase):
    def add_advance_notice(
        self,
        *,
        account_id: int,
        issuer: str,
        amount_cents: int,
        due_date: date,
        received_at: datetime,
    ) -> None:
        with self._connect() as connection, connection:  # the second commits it
            connection.execute(
                "INSERT INTO advance_notice (account_id, issuer, amount_cents, "
                "due_date, received_at) VALUES (?, ?, ?, ?, ?)",
                (
                    account_id,
                    issuer,
                    amount_cents,
                    due_date.isoformat(),
                    received_at.strftime("%Y-%m-%d %H:%M"),
                ),
            )

    def advance_notice(self, notice_id: int) -> dict[str, Any] | None:
        """One notice, ignored or not: its id, account name, issuer, amount_cents
        (negative), due_date and ignored flag; None when there is none."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                f"{_COLUMNS} WHERE n.id = ?", (notice_id,)
            ).fetchone()
            return dict(row) if row else None

    def advance_notices(self) -> list[dict[str, Any]]:
        """The notices the owner has not ignored, as advance_notice reads them, the
        oldest first: a later one for the same payment is the bank's latest word."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                f"{_COLUMNS} WHERE n.ignored_at IS NULL ORDER BY n.received_at, n.id"
            )
            return [dict(row) for row in rows]

    def ignore_advance_notice(
        self, notice_id: int, *, summary: str, changed_at: datetime
    ) -> int | None:
        """Close a notice's «does it repeat?» card, as one undoable change; its id, or
        None when there is no such notice or it is ignored already."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM advance_notice WHERE id = ? AND ignored_at IS NULL",
                (notice_id,),
            ).fetchone()
            if row is None:
                return None
            connection.execute(
                "UPDATE advance_notice SET ignored_at = ? WHERE id = ?",
                (changed_at.strftime("%Y-%m-%d %H:%M"), notice_id),
            )
            return _log_change(
                connection,
                "ignore_advance_notice",
                summary,
                {"advance_notice": [dict(row)]},
                changed_at,
            )
