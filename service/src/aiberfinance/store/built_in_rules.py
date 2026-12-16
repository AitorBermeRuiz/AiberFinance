"""What the built-in rules look up: whether their row is still there, the cash account
and the expense a line may cancel."""

from datetime import date

from aiberfinance.store.base import StoreBase


class BuiltInRulesStore(StoreBase):
    def built_in_rule(self, code: str) -> int | None:
        """The id of the built-in rule's row; None when it was deleted: it is off."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT id FROM rule WHERE built_in_code = ?", (code,)
            ).fetchone()
            return int(row[0]) if row else None

    def cash_account(self) -> int | None:
        """The one cash account; None when none or several are."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id FROM account WHERE kind = 'cash' LIMIT 2"
            ).fetchall()
            return int(rows[0][0]) if len(rows) == 1 else None

    def cancelled_expense(
        self, account_id: int, merchant: str, amount_cents: int, day: date
    ) -> int | None:
        """The id of the expense of that account, merchant and day, from a statement
        line, of exactly that money out, that nothing pays back yet; the first. None
        when there is none."""
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT m.id FROM movement m
                 WHERE m.account_id = :account AND m.source = 'statement'
                   AND m.date = :day AND m.amount_cents = -:amount AND m.pair_id IS NULL
                   AND casefold(m.merchant) = casefold(:merchant)
                   AND EXISTS (SELECT 1 FROM statement_line l WHERE l.movement_id = m.id)
                   AND NOT EXISTS (SELECT 1 FROM split s WHERE s.refund_of_id = m.id)
                 ORDER BY m.id LIMIT 1
                """,
                {
                    "account": account_id,
                    "day": day.isoformat(),
                    "amount": amount_cents,
                    "merchant": merchant,
                },
            ).fetchone()
            return int(row[0]) if row else None
