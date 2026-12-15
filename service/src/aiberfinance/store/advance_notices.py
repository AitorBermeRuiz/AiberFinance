"""Advance notices: charges the bank announces before making them. Not movements."""

from datetime import date, datetime

from aiberfinance.store.base import StoreBase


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
