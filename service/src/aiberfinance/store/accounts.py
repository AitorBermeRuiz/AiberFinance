"""Accounts and cards: where a movement is booked."""

import sqlite3
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal

from aiberfinance.store.account_rules import account_problem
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

    def account_figures(self, as_of: str | None = None) -> list[dict[str, Any]]:
        """Every account with its start date, its opening balance and its balance: the
        opening balance plus the movements dated from the start date, which no
        settlement or top-up is. With as_of ('YYYY-MM-DD'), only those up to that day."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT a.id, a.name, a.kind, a.bank, a.start_date, "
                "a.opening_balance_cents, a.opening_balance_cents + "
                "coalesce((SELECT sum(amount_cents) FROM movement m "
                "WHERE m.account_id = a.id AND m.date >= a.start_date AND m.date <= ?), 0) "
                "AS balance_cents FROM account a ORDER BY a.id",
                (as_of or "9999-12-31",),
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
        changes: dict[str, Any],
        *,
        summary: Callable[[dict[str, Any], dict[str, Any]], str],
        changed_at: datetime,
    ) -> (
        tuple[int, str]
        | Literal[
            "no_account",
            "name_taken",
            "bank_taken",
            "kind_taken",
            "kind_locked",
            "bank_on_non_bank",
        ]
    ):
        """Create an account (None; changes hold name, kind, bank, start_date and
        opening_balance_cents) or apply changes to account_id, read inside the
        transaction so that two changes never lose one another, and log it for undo;
        (change id, summary(before, after), before being {} for a new one). Refused by
        account_problem, and when the cash or investments account would change kind."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM account WHERE id = ?", (account_id,)
            ).fetchone()
            if account_id is not None and row is None:
                return "no_account"
            before = dict(row) if row else {}
            fields = {**before, **changes}
            # A bank belongs to bank accounts only.
            if row and changes.get("kind", "bank") != "bank" and "bank" not in changes:
                fields["bank"] = None
            if (
                row is not None
                and row["kind"] != "bank"
                and fields["kind"] != row["kind"]
            ):
                return "kind_locked"
            problem = account_problem(connection, account_id, fields)
            if problem:
                return problem
            text = summary(before, fields)
            if row is None:
                cursor = connection.execute(
                    "INSERT INTO account (name, kind, bank, start_date, "
                    "opening_balance_cents) VALUES (:name, :kind, :bank, "
                    ":start_date, :opening_balance_cents)",
                    fields,
                )
                logged = {"account": [{"id": cursor.lastrowid}]}
            else:
                connection.execute(
                    "UPDATE account SET name = :name, kind = :kind, bank = :bank, "
                    "start_date = :start_date, "
                    "opening_balance_cents = :opening_balance_cents WHERE id = :id",
                    fields,
                )
                logged = {"account": [before]}
            return _log_change(connection, "account", text, logged, changed_at), text

    def save_card(
        self,
        card_id: int | None,
        fields: dict[str, Any],
        *,
        summary: Callable[[dict[str, Any] | None], str],
        changed_at: datetime,
    ) -> (
        tuple[int, str]
        | Literal["no_card", "no_account", "digits_taken", "second_card"]
    ):
        """Create a card (None; fields account_id, kind, name, last4, start_date,
        opening_cents) or apply fields (name, start_date, opening_cents) to card_id,
        read inside the transaction, whose digits are written once. Logs the change
        for undo without the digits; (change id, summary(the card as it was, None for a
        new one)). Refused when another card of the account's bank ends in them."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            if card_id is not None:
                row = connection.execute(
                    f"SELECT {CARD_COLUMNS} FROM card WHERE id = ?", (card_id,)
                ).fetchone()
                if row is None:
                    return "no_card"
                merged = {**dict(row), **fields}
                if row["kind"] == "debit":
                    merged["opening_cents"] = 0
                connection.execute(
                    "UPDATE card SET name = :name, start_date = :start_date, "
                    "opening_cents = :opening_cents WHERE id = :id",
                    merged,
                )
                before = {"card": [dict(row)]}
                text = summary(dict(row))
            else:
                bank = connection.execute(
                    "SELECT bank FROM account WHERE id = ?", (fields["account_id"],)
                ).fetchone()
                if bank is None:
                    return "no_account"
                # shortcut: one credit and one virtual card per account, as the
                # statements are matched to the only one; upgrade when a bank's
                # statements say which card they are for.
                if (
                    fields["kind"] != "debit"
                    and connection.execute(
                        "SELECT 1 FROM card WHERE account_id = ? AND kind = ?",
                        (fields["account_id"], fields["kind"]),
                    ).fetchone()
                ):
                    return "second_card"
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
                text = summary(None)
            return _log_change(connection, "card", text, before, changed_at), text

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
