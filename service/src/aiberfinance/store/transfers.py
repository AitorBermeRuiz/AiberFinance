"""Transfers: a notice that is the real side of a created one joins it."""

import sqlite3
from datetime import date, datetime

from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import _log_change


class TransfersStore(StoreBase):
    def join_created_side(
        self,
        *,
        account_id: int,
        day: date,
        time: str | None,
        amount_cents: int,
        contact: str | None,
        memo: str | None,
        summary: str,
        changed_at: datetime,
    ) -> int | None:
        """Join the movement a notice tells of with the created side of a transfer it
        is the real side of (ADR 0003): in its account, of its amount, dated within
        three days, the nearest. That side becomes captured, with the notice's date,
        time, and contact and memo when it has them; one undoable change. Its id, or
        None when no side matches."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """
                SELECT * FROM movement
                 WHERE source = 'created' AND account_id = :account
                   AND amount_cents = :amount
                   AND abs(julianday(date) - julianday(:day)) <= 3
                 ORDER BY abs(julianday(date) - julianday(:day)), id
                 LIMIT 1
                """,
                {"account": account_id, "amount": amount_cents, "day": day.isoformat()},
            ).fetchone()
            if row is None:
                return None
            connection.execute(
                "UPDATE movement SET source = 'captured', date = ?, time = ?, "
                "contact = coalesce(?, contact), memo = coalesce(?, memo) WHERE id = ?",
                (day.isoformat(), time, contact, memo, row["id"]),
            )
            _log_change(
                connection, "join", summary, {"movement": [dict(row)]}, changed_at
            )
            joined: int = row["id"]
            return joined
