"""Recurring payments: the expense rules that have a frequency, and the charges that
fulfil them."""

import sqlite3
from datetime import datetime
from typing import Any

from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import _log_change

# A fragment of SQL: expense m is a charge of recurring rule r, which is the rule that
# classifies it: it matches (the merchant contains the text, and the amount is the
# rule's, if it has one) and no other expense rule is more specific (an amount before
# none, then the longer text, then the older rule), as the store's _MOST_SPECIFIC reads.
CHARGE_OF = """m.amount_cents < 0 AND m.pair_id IS NULL
               AND EXISTS (SELECT 1 FROM split x
                            WHERE x.movement_id = m.id AND x.kind = 'expense')
               AND instr(casefold(m.merchant), casefold(r.match_text)) > 0
               AND (r.amount_cents IS NULL OR r.amount_cents = -m.amount_cents)
               AND NOT EXISTS (
                 SELECT 1 FROM rule o
                  WHERE o.kind = 'expense' AND o.id <> r.id
                    AND instr(casefold(m.merchant), casefold(o.match_text)) > 0
                    AND (o.amount_cents IS NULL OR o.amount_cents = -m.amount_cents)
                    AND (o.amount_cents IS NOT NULL, length(o.match_text), -o.id)
                      > (r.amount_cents IS NOT NULL, length(r.match_text), -r.id))"""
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

    def stop_recurring(
        self, rule_id: int, month: str, *, summary: str, changed_at: datetime
    ) -> int | None:
        """Not expected from this month on, logged with the rule as it was; the change
        id, or None when no recurring payment has this id."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            rule = connection.execute(
                "SELECT * FROM rule WHERE id = ? AND frequency IS NOT NULL", (rule_id,)
            ).fetchone()
            if rule is None:
                return None
            connection.execute(
                "UPDATE rule SET until_month = ? WHERE id = ?", (month, rule_id)
            )
            before: dict[str, list[dict[str, Any]]] = {
                "rule": [dict(rule)],
                "movement": [],
                "split": [],
                "proposal": [],
            }
            return _log_change(connection, "change_rule", summary, before, changed_at)

    def expense_history(self, since: str) -> list[dict[str, Any]]:
        """Every expense with a merchant dated since ('YYYY-MM-DD'), oldest first: its id, merchant, date and
        amount_cents (positive). Transfers and money in are not expenses."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT id, merchant, date, -amount_cents AS amount_cents FROM movement "
                "WHERE amount_cents < 0 AND pair_id IS NULL AND merchant IS NOT NULL "
                "AND date >= ? ORDER BY date, id",
                (since,),
            )
            return [dict(row) for row in rows]

    def repeat_dismissed(self) -> set[str]:
        """The merchants (as subjects) the owner answered «No» to."""
        with self._connect() as connection:
            return {
                subject
                for (subject,) in connection.execute(
                    "SELECT subject FROM remembered WHERE kind = 'repeat_dismissed'"
                )
            }

    def dismiss_repeat(
        self, subject: str, *, summary: str, changed_at: datetime
    ) -> int | None:
        """Remember the answer «No» as one undoable change, its id; None when it is
        remembered already."""
        with self._connect() as connection, connection:  # the second commits all
            connection.execute("BEGIN IMMEDIATE")
            done = connection.execute(
                "INSERT OR IGNORE INTO remembered (kind, subject, happened_at) "
                "VALUES ('repeat_dismissed', ?, ?)",
                (subject, changed_at.strftime("%Y-%m-%d %H:%M")),
            )
            if done.rowcount == 0:
                return None
            return _log_change(
                connection,
                "repeat_dismissed",
                summary,
                {"remembered": [{"kind": "repeat_dismissed", "subject": subject}]},
                changed_at,
            )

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
                 ORDER BY m.date, m.time, m.id
                """
            )
            return [dict(row) for row in rows]
