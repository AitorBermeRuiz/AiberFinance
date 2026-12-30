"""The expenses an incoming payment can pay back, as step 2 and the search read them."""

import sqlite3
from datetime import date
from typing import Any

from aiberfinance.store.base import StoreBase
from aiberfinance.store.category_room import left_to_pay_back, net_spent
from aiberfinance.store.movements import OWED, REFUNDED

# How many days before its charge a payment is found by its memo: a longer reach would take
# one too many to the next month's charge of the same subscription.
EARLY_DAYS = 5


class PayBackStore(StoreBase):
    def refund_candidates(self, day: date, amount_cents: int) -> list[dict[str, Any]]:
        """The expenses an incoming payment of this day and amount can pay back, the
        latest first: dated in the 30 days before it, with at least that much left once
        the refunds already pointing at them, pending ones too, are taken off, and in
        their category. Each
        with its id, merchant, owed_cents (what it is still owed of its expected
        refund, None when it is not marked) and of_asset (its category belongs to an
        asset)."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                f"""
                SELECT m.id, m.merchant, {OWED} AS owed_cents,
                       k.asset_id IS NOT NULL AS of_asset
                  FROM movement m
                  JOIN split s ON s.movement_id = m.id AND s.kind = 'expense'
                  JOIN category k ON k.id = s.category_id
                 WHERE m.date BETWEEN date(:day, '-30 days') AND :day
                   AND {left_to_pay_back(REFUNDED)} >= :amount
                 ORDER BY m.date DESC, m.time DESC, m.id DESC
                """,
                {"day": day.isoformat(), "amount": amount_cents},
            )
            return [dict(row) for row in rows]

    def refund_candidates_after(
        self, day: date, amount_cents: int, days: int = 30
    ) -> list[dict[str, Any]]:
        """As refund_candidates, but those dated in that many days after the payment, the
        earliest first. 30 is the window in which their arrival pays a waiting rule's
        payment back."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                f"""
                SELECT m.id, m.merchant, {OWED} AS owed_cents,
                       k.asset_id IS NOT NULL AS of_asset
                  FROM movement m
                  JOIN split s ON s.movement_id = m.id AND s.kind = 'expense'
                  JOIN category k ON k.id = s.category_id
                 WHERE m.date > :day AND m.date <= date(:day, :reach)
                   AND {left_to_pay_back(REFUNDED)} >= :amount
                 ORDER BY m.date, m.time, m.id
                """,
                {
                    "day": day.isoformat(),
                    "amount": amount_cents,
                    "reach": f"+{days} days",
                },
            )
            return [dict(row) for row in rows]

    def owed_refunds_of_asset(self, asset_id: int, day: date) -> list[dict[str, Any]]:
        """The expenses in a category of the asset, dated up to day, still owed some
        of their expected refund, the oldest first; each with its id, its owed_cents,
        and its category_id and month with what that has left (category_left_cents)."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                f"""
                SELECT m.id, {OWED} AS owed_cents, s.category_id,
                       substr(m.date, 1, 7) AS month,
                       {net_spent("s.category_id", "substr(m.date, 1, 7)")}
                         AS category_left_cents
                  FROM movement m
                  JOIN split s ON s.movement_id = m.id AND s.kind = 'expense'
                  JOIN category k ON k.id = s.category_id
                 WHERE m.date <= :day AND {OWED} > 0 AND k.asset_id = :asset
                 GROUP BY m.id  -- once, however many of its splits are of the asset
                 ORDER BY m.date, m.time, m.id
                """,
                {"asset": asset_id, "day": day.isoformat()},
            )
            return [dict(row) for row in rows]
