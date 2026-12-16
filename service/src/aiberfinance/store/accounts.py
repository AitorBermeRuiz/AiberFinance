"""Accounts and cards: where a movement is booked."""

import sqlite3
from typing import Any

from aiberfinance.store.base import StoreBase


class AccountsStore(StoreBase):
    def accounts(self) -> list[dict[str, Any]]:
        """Every account: id, name, kind and the bank it is of (None for cash and
        investments)."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT id, name, kind, bank FROM account ORDER BY id"
            )
            return [dict(row) for row in rows]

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

    def bank_account(self, bank: str) -> int | None:
        """The id of the one bank account of this bank; None when none or several are,
        as guessing could book a movement to the wrong account."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id FROM account WHERE kind = 'bank' AND bank = ? LIMIT 2",
                (bank,),
            ).fetchall()
            return rows[0][0] if len(rows) == 1 else None


def card_for_line(
    connection: sqlite3.Connection, account_id: int, kind: str
) -> int | None:
    """The one card a settlement or a top-up line of this account is for: the credit
    card of a settlement, the virtual card of a top-up. None when the account has none
    or several, as guessing could settle the wrong card."""
    card_kind = "credit" if kind == "settlement" else "virtual"
    rows = connection.execute(
        "SELECT id FROM card WHERE account_id = ? AND kind = ? LIMIT 2",
        (account_id, card_kind),
    ).fetchall()
    return int(rows[0][0]) if len(rows) == 1 else None
