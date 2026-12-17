"""Recurring payments: the expense rules that have a frequency, and the charges that
fulfil them."""

import sqlite3
from typing import Any

from aiberfinance.store.base import StoreBase

# A fragment of SQL: expense m is a charge of recurring rule r. Same reading as the rule
# that classifies it: the merchant contains the text, and the amount is the rule's, if it has one.
CHARGE_OF = """m.amount_cents < 0 AND m.pair_id IS NULL
               AND instr(casefold(m.merchant), casefold(r.match_text)) > 0
               AND (r.amount_cents IS NULL OR r.amount_cents = -m.amount_cents)"""
# Whether movement m is one: a fragment of SQL.
IS_RECURRING = f"""EXISTS (SELECT 1 FROM rule r
                             WHERE r.frequency IS NOT NULL AND {CHARGE_OF})"""


class RecurringStore(StoreBase):
    def recurring_payments(self) -> list[dict[str, Any]]:
        """Every recurring payment as the owner wrote it: amount, day and account are
        what was written, which a real charge overrides."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT r.id, r.match_text, r.display_name, r.frequency, r.month, r.day,
                       r.recurring_amount_cents AS written_amount_cents,
                       r.from_month, r.until_month, k.name AS category,
                       k.asset_id IS NOT NULL AS flat, a.name AS written_account
                  FROM rule r
                  JOIN category k ON k.id = r.category_id
                  LEFT JOIN account a ON a.id = r.account_id
                 WHERE r.frequency IS NOT NULL
                 ORDER BY r.id
                """
            )
            return [dict(row) for row in rows]

    def recurring_charges(self) -> list[dict[str, Any]]:
        """The expenses each recurring payment's rule classifies, oldest first:
        its rule_id, date, amount_cents (positive) and account."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                f"""
                SELECT r.id AS rule_id, m.date, -m.amount_cents AS amount_cents,
                       a.name AS account
                  FROM rule r
                  JOIN movement m ON {CHARGE_OF}
                  JOIN account a ON a.id = m.account_id
                 WHERE r.frequency IS NOT NULL
                   AND EXISTS (SELECT 1 FROM split s
                                WHERE s.movement_id = m.id AND s.kind = 'expense')
                 ORDER BY m.date, m.time, m.id
                """
            )
            return [dict(row) for row in rows]
