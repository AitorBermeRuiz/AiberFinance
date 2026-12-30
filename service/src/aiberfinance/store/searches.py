"""What proposals search among: the owner's past choices, and the expenses a payment
can pay back or be split among."""

import json
import sqlite3
from collections.abc import Callable
from datetime import date
from typing import Any, Literal

from aiberfinance.store.base import StoreBase
from aiberfinance.store.category_room import category_left_if_refunded, left_to_pay_back
from aiberfinance.store.movements import OWED, REFUNDED

# Exclude the parts that the owner is replacing.
REFUNDED_BESIDES = """(SELECT ifnull(sum(r.amount_cents), 0)
                 FROM split r
                WHERE r.refund_of_id = m.id AND r.movement_id <> :payment)"""
# The owner may displace a proposal, never a confirmed refund.
CONFIRMED_BESIDES = """(SELECT ifnull(sum(r.amount_cents), 0)
                 FROM split r JOIN movement p ON p.id = r.movement_id
                WHERE r.refund_of_id = m.id AND r.movement_id <> :payment
                  AND p.status = 'confirmed')"""
# The same of a category's refunds, as category_room counts them.
CONFIRMED_BESIDES_IT = "paid.status = 'confirmed' AND paid.id <> :payment"


class SearchesStore(StoreBase):
    def confirmed_payment_splits(
        self, contact: str, amount_cents: int
    ) -> list[tuple[str, str | None, str | None]]:
        """(kind, category, merchant of the expense it refunds) of each split of the latest
        confirmed incoming payment of that amount from contact; empty when none."""
        with self._connect() as connection:
            return connection.execute(
                """
                SELECT s.kind, k.name, e.merchant
                  FROM split s
                  LEFT JOIN category k ON k.id = s.category_id
                  LEFT JOIN movement e ON e.id = s.refund_of_id
                 WHERE s.movement_id = (
                         SELECT id FROM movement
                          WHERE status = 'confirmed' AND contact = :contact
                            AND amount_cents = :amount
                          ORDER BY date DESC, id DESC LIMIT 1)
                 ORDER BY s.id
                """,
                {"contact": contact, "amount": amount_cents},
            ).fetchall()

    def recent_expenses(self, day: date) -> list[dict[str, Any]]:
        """The expenses dated in the 30 days up to day, the latest first, each with its
        id, date, time, merchant, memo, category, cost_cents, remaining_cents (counting
        pending refunds) and owed_cents (None when it is not marked)."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                f"""
                SELECT m.id, m.date, m.time, m.merchant, m.memo, k.name AS category,
                       -m.amount_cents AS cost_cents,
                       {left_to_pay_back(REFUNDED)} AS remaining_cents,
                       {OWED} AS owed_cents
                  FROM movement m
                  JOIN split s ON s.movement_id = m.id AND s.kind = 'expense'
                  JOIN category k ON k.id = s.category_id
                 WHERE m.date BETWEEN date(:day, '-30 days') AND :day
                 ORDER BY m.date DESC, m.time DESC, m.id DESC
                """,
                {"day": day.isoformat()},
            )
            return [dict(row) for row in rows]

    def split_candidates(
        self,
        payment_id: int,
        day: date,
        text: str | None,
        ticked: list[int],
        amount: int,
    ) -> list[dict[str, Any]]:
        """The expenses an incoming payment of this day can be split among, the latest
        first: the ticked ones, and those with something left that, given text, hold it
        in their merchant or memo in any case, of any date, or else are dated in the 30
        days up to the day. Each with its id, date, time, merchant (its memo when it has
        none), remaining_cents, owed_cents, and its category and month
        (category_month) with what they have left together (category_left_cents, None when
        the category has no refund of its own there), excluding the payment's own
        parts. Keep other reservations when the payment fits without displacing them."""
        reserved = f"""CASE WHEN -m.amount_cents - {REFUNDED_BESIDES} >= :amount
                            THEN {REFUNDED_BESIDES} ELSE {CONFIRMED_BESIDES} END"""
        left = left_to_pay_back(reserved, CONFIRMED_BESIDES_IT)
        at_most = left_to_pay_back(CONFIRMED_BESIDES, CONFIRMED_BESIDES_IT)
        shared = category_left_if_refunded(CONFIRMED_BESIDES_IT)
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                f"""
                SELECT m.id, m.date, m.time, coalesce(m.merchant, m.memo) AS merchant,
                       {left} AS remaining_cents,
                       max(m.expected_refund_cents - {reserved}, 0) AS owed_cents,
                       s.category_id || ' ' || substr(m.date, 1, 7) AS category_month,
                       {shared} AS category_left_cents
                  FROM movement m
                  JOIN split s ON s.movement_id = m.id AND s.kind = 'expense'
                 WHERE m.id IN (SELECT value FROM json_each(:ticked))
                    OR ({at_most} > 0
                        AND CASE WHEN :text IS NULL
                                 THEN m.date BETWEEN date(:day, '-30 days') AND :day
                                 ELSE instr(casefold(m.merchant), casefold(:text)) > 0
                                   OR instr(casefold(m.memo), casefold(:text)) > 0
                             END)
                 ORDER BY m.date DESC, m.time DESC, m.id DESC
                """,
                {
                    "payment": payment_id,
                    "amount": amount,
                    "day": day.isoformat(),
                    "text": text,
                    "ticked": json.dumps(ticked),
                },
            )
            return [dict(row) for row in rows]

    def latest_expense_category(
        self, column: Literal["merchant", "memo"], matches: Callable[[str], bool]
    ) -> str | None:
        """The category of the latest confirmed expense whose text in that column
        matches; None when none does."""
        if column not in ("merchant", "memo"):  # spliced into SQL
            raise ValueError(f"no movement text {column!r}")
        with self._connect() as connection:
            # CROSS JOIN keeps SQLite on the date index: the rows come already in order,
            # one at a time, and the search stops at the first that matches.
            rows = connection.execute(
                f"""
                SELECT m.{column}, k.name
                  FROM movement m
                 CROSS JOIN split s ON s.movement_id = m.id AND s.kind = 'expense'
                  JOIN category k ON k.id = s.category_id
                 WHERE m.status = 'confirmed' AND m.{column} IS NOT NULL
                 -- Within a day, the last entered: not every movement has a time.
                 ORDER BY m.date DESC, m.id DESC
                """
            )
            return next((category for text, category in rows if matches(text)), None)
