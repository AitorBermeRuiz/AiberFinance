"""What a month's reconciliation reads from the store: the statements and their lines
against the movements, per bank account."""

import sqlite3
from typing import Any

from aiberfinance.store.base import StoreBase


class ReconciliationStore(StoreBase):
    def bank_accounts(self) -> list[dict[str, Any]]:
        """The bank accounts, oldest first, each with when it started and the day its
        latest upload covers up to (None when nothing was uploaded)."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT a.id, a.name, a.start_date, (SELECT max(covers_until) "
                "FROM statement s WHERE s.account_id = a.id AND s.card_id IS NULL) "
                "AS uploaded_until FROM account a WHERE a.kind = 'bank' ORDER BY a.id"
            )
            return [dict(row) for row in rows]

    def missing_stretches(self, account_id: int) -> list[dict[str, str]]:
        """Where the balances of the account's lines do not chain: each line whose
        balance minus its amount is not the balance of the line before, as that
        line's day and its own. The lines of every upload are taken as one list, by
        operation day, and each file's order within a day."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT after, before FROM (
                  SELECT lag(booking_date) OVER chain AS after,
                         booking_date AS before,
                         balance_cents - amount_cents AS expected,
                         lag(balance_cents) OVER chain AS previous
                    FROM statement_line
                   WHERE account_id = ? AND card_id IS NULL
                     AND balance_cents IS NOT NULL
                  WINDOW chain AS (ORDER BY booking_date, statement_id, position)
                ) WHERE previous IS NOT expected AND after IS NOT NULL
                """,
                (account_id,),
            )
            return [dict(row) for row in rows]

    def lines_without_movement(
        self, account_id: int, month: str
    ) -> list[dict[str, Any]]:
        """The account's lines operated in the month ('YYYY-MM') that are joined to no
        movement, bar settlements and top-ups, which have none."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT id, booking_date AS date, text, amount_cents FROM statement_line "
                "WHERE account_id = ? AND card_id IS NULL AND kind = 'normal' "
                "AND movement_id IS NULL AND substr(booking_date, 1, 7) = ? "
                "ORDER BY booking_date, statement_id, position",
                (account_id, month),
            )
            return [dict(row) for row in rows]

    def corrected_amounts(self, account_id: int, month: str) -> list[dict[str, Any]]:
        """The account's movements dated in the month ('YYYY-MM') whose statement line
        corrected their amount."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT id, date, coalesce(merchant, contact, memo, '') AS text, "
                "amount_cents, notice_amount_cents FROM movement "
                "WHERE account_id = ? AND substr(date, 1, 7) = ? "
                "AND notice_amount_cents IS NOT NULL ORDER BY date, id",
                (account_id, month),
            )
            return [dict(row) for row in rows]

    def lines_to_join(self, movement_id: int) -> list[dict[str, Any]]:
        """The statement lines the movement could be joined with by hand: its account's,
        its direction, booked within a week of its date, and joined to no movement but
        the one they brought. Nearest first."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT l.id, l.booking_date AS date, l.text, l.amount_cents,
                       l.movement_id
                  FROM statement_line l JOIN movement m ON m.id = :id
                 WHERE l.account_id = m.account_id AND l.card_id IS NULL
                   AND l.kind = 'normal'
                   AND (l.amount_cents < 0) = (m.amount_cents < 0)
                   AND abs(julianday(l.booking_date) - julianday(m.date)) <= 7
                   AND (l.movement_id IS NULL
                        OR (SELECT source FROM movement b WHERE b.id = l.movement_id)
                           = 'statement')
                 ORDER BY abs(julianday(l.booking_date) - julianday(m.date)), l.id
                """,
                {"id": movement_id},
            )
            return [dict(row) for row in rows]

    def movements_without_line(
        self, account_id: int, start_date: str, until: str
    ) -> list[dict[str, Any]]:
        """The account's movements dated from start_date up to the day before until
        that no line is joined to. A virtual card's purchases expect none, and a
        credit card's are in the card's own file."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT m.id, m.date, coalesce(m.merchant, m.contact, m.memo, '') AS text,
                       m.amount_cents
                  FROM movement m
                 WHERE m.account_id = ? AND m.date >= ? AND m.date < ?
                   AND (m.card_id IS NULL
                        OR (SELECT kind FROM card WHERE id = m.card_id) = 'debit')
                   AND NOT EXISTS (SELECT 1 FROM statement_line l
                                    WHERE l.movement_id = m.id)
                 ORDER BY m.date, m.id
                """,
                (account_id, start_date, until),
            )
            return [dict(row) for row in rows]
