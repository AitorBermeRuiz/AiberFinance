"""Accounts and cards: where a movement is booked."""

import sqlite3
from datetime import datetime
from typing import Any, Literal

from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import _log_change

# A card as the change log keeps it: never its last four digits, which stay in card.last4.
CARD_COLUMNS = "id, account_id, kind, name, start_date, opening_cents"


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

    def account_figures(self) -> list[dict[str, Any]]:
        """Every account with its start date, its opening balance and its balance: the
        opening balance plus the movements dated from the start date, which no
        settlement or top-up is."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT a.id, a.name, a.kind, a.bank, a.start_date, "
                "a.opening_balance_cents, a.opening_balance_cents + "
                "coalesce((SELECT sum(amount_cents) FROM movement m "
                "WHERE m.account_id = a.id AND m.date >= a.start_date), 0) "
                "AS balance_cents FROM account a ORDER BY a.id"
            )
            return [dict(row) for row in rows]

    def card_figures(self) -> list[dict[str, Any]]:
        """Every card with whether its last four digits are set, never which."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                f"SELECT {CARD_COLUMNS}, last4 IS NOT NULL AS last4_set "
                "FROM card ORDER BY id"
            )
            return [dict(row) for row in rows]

    def save_account(
        self,
        account_id: int | None,
        fields: dict[str, Any],
        *,
        summary: str,
        changed_at: datetime,
    ) -> int | Literal["no_account", "name_taken", "bank_taken", "kind_taken"]:
        """Create an account (None) or replace the fields of account_id (name, kind,
        bank, start_date, opening_balance_cents), and log the change for undo; its
        change id. Refused when another account has the name, in any case, or the bank, or is
        the cash or the investments account: the system has one of each."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM account WHERE id = ?", (account_id,)
            ).fetchone()
            if account_id is not None and row is None:
                return "no_account"
            others = connection.execute(
                "SELECT name, bank, kind FROM account WHERE id IS NOT ?", (account_id,)
            ).fetchall()
            if any(o["name"].casefold() == fields["name"].casefold() for o in others):
                return "name_taken"
            if fields["kind"] != "bank" and any(
                o["kind"] == fields["kind"] for o in others
            ):
                return "kind_taken"
            if fields["bank"] is not None and any(
                o["bank"] == fields["bank"] for o in others
            ):
                return "bank_taken"
            if row is None:
                cursor = connection.execute(
                    "INSERT INTO account (name, kind, bank, start_date, "
                    "opening_balance_cents) VALUES (:name, :kind, :bank, "
                    ":start_date, :opening_balance_cents)",
                    fields,
                )
                before = {"account": [{"id": cursor.lastrowid}]}
            else:
                connection.execute(
                    "UPDATE account SET name = :name, kind = :kind, bank = :bank, "
                    "start_date = :start_date, "
                    "opening_balance_cents = :opening_balance_cents WHERE id = :id",
                    fields | {"id": account_id},
                )
                before = {"account": [dict(row)]}
            return _log_change(connection, "account", summary, before, changed_at)

    def save_card(
        self,
        card_id: int | None,
        fields: dict[str, Any],
        *,
        summary: str,
        changed_at: datetime,
    ) -> int | Literal["no_card", "no_account", "digits_taken"]:
        """Create a card (None; fields account_id, kind, name, last4, start_date,
        opening_cents) or replace the name, start date and opening figure of card_id,
        whose digits are written once. Logs the change for undo without the digits;
        its change id. Refused when another card of the account's bank ends in them."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            if card_id is not None:
                row = connection.execute(
                    f"SELECT {CARD_COLUMNS} FROM card WHERE id = ?", (card_id,)
                ).fetchone()
                if row is None:
                    return "no_card"
                connection.execute(
                    "UPDATE card SET name = :name, start_date = :start_date, "
                    "opening_cents = :opening_cents WHERE id = :id",
                    fields | {"id": card_id},
                )
                before = {"card": [dict(row)]}
            else:
                bank = connection.execute(
                    "SELECT bank FROM account WHERE id = ?", (fields["account_id"],)
                ).fetchone()
                if bank is None:
                    return "no_account"
                if (
                    fields["last4"]
                    and connection.execute(
                        "SELECT 1 FROM card JOIN account ON account.id = card.account_id "
                        "WHERE account.bank IS ? AND card.last4 = ?",
                        (bank["bank"], fields["last4"]),
                    ).fetchone()
                ):
                    return "digits_taken"
                cursor = connection.execute(
                    "INSERT INTO card (account_id, kind, name, last4, start_date, "
                    "opening_cents) VALUES (:account_id, :kind, :name, :last4, "
                    ":start_date, :opening_cents)",
                    fields,
                )
                before = {"card": [{"id": cursor.lastrowid}]}
            return _log_change(connection, "card", summary, before, changed_at)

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

    def one_card(self, account_id: int, kind: str) -> int | None:
        """The id of the one card of this kind of the account; None when none or several
        are."""
        with self._connect() as connection:
            return card_of_kind(connection, account_id, kind)

    def bank_account(self, bank: str) -> int | None:
        """The id of the one bank account of this bank; None when none or several are,
        as guessing could book a movement to the wrong account."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id FROM account WHERE kind = 'bank' AND bank = ? LIMIT 2",
                (bank,),
            ).fetchall()
            return rows[0][0] if len(rows) == 1 else None


def card_of_kind(
    connection: sqlite3.Connection, account_id: int, kind: str
) -> int | None:
    """The one card of this kind of the account; None when it has none or several, as
    guessing could book to the wrong card."""
    rows = connection.execute(
        "SELECT id FROM card WHERE account_id = ? AND kind = ? LIMIT 2",
        (account_id, kind),
    ).fetchall()
    return int(rows[0][0]) if len(rows) == 1 else None


def card_for_line(
    connection: sqlite3.Connection, account_id: int, kind: str
) -> int | None:
    """The card a settlement or a top-up line of this account is for: the credit card of
    a settlement, the virtual card of a top-up."""
    return card_of_kind(
        connection, account_id, "credit" if kind == "settlement" else "virtual"
    )
