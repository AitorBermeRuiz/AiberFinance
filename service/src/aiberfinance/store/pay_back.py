"""The expenses an incoming payment can pay back, as step 2 and the search read them:
in a transaction of its own, or within one that is changing them."""

import sqlite3
from datetime import date
from typing import Any

from aiberfinance.store.base import StoreBase
from aiberfinance.store.movements import OWED, REFUNDED


class ExpensesReading:
    """The reads, on a connection that may be inside a transaction: they see its
    writes."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def refund_candidates(self, day: date, amount_cents: int) -> list[dict[str, Any]]:
        """The expenses an incoming payment of this day and amount can pay back, the
        latest first: dated in the 30 days before it, with at least that much left once
        the refunds already pointing at them, pending ones too, are taken off. Each
        with its id, merchant, owed_cents (what it is still owed of its expected
        refund, None when it is not marked) and of_asset (its category belongs to an
        asset)."""
        connection = self._connection
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            f"""
            SELECT m.id, m.merchant, {OWED} AS owed_cents,
                   k.asset_id IS NOT NULL AS of_asset
              FROM movement m
              JOIN split s ON s.movement_id = m.id AND s.kind = 'expense'
              JOIN category k ON k.id = s.category_id
             WHERE m.date BETWEEN date(:day, '-30 days') AND :day
               AND -m.amount_cents - {REFUNDED} >= :amount
             ORDER BY m.date DESC, m.time DESC, m.id DESC
            """,
            {"day": day.isoformat(), "amount": amount_cents},
        )
        return [dict(row) for row in rows]

    def refund_candidates_after(
        self, day: date, amount_cents: int
    ) -> list[dict[str, Any]]:
        """As refund_candidates, but those dated in the 30 days after the payment, the
        earliest first: the window in which their arrival pays a waiting rule's
        payment back."""
        connection = self._connection
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            f"""
            SELECT m.id, m.merchant, {OWED} AS owed_cents,
                   k.asset_id IS NOT NULL AS of_asset
              FROM movement m
              JOIN split s ON s.movement_id = m.id AND s.kind = 'expense'
              JOIN category k ON k.id = s.category_id
             WHERE m.date > :day AND m.date <= date(:day, '+30 days')
               AND -m.amount_cents - {REFUNDED} >= :amount
             ORDER BY m.date, m.time, m.id
            """,
            {"day": day.isoformat(), "amount": amount_cents},
        )
        return [dict(row) for row in rows]

    def owed_refunds_of_asset(self, asset_id: int, day: date) -> list[dict[str, Any]]:
        """The expenses in a category of the asset, dated up to day, still owed some
        of their expected refund, the oldest first; each with its id and owed_cents."""
        connection = self._connection
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            f"""
            SELECT m.id, {OWED} AS owed_cents
              FROM movement m
             WHERE m.date <= :day AND {OWED} > 0
               AND EXISTS (  -- once, however many of its splits are of the asset
                   SELECT 1 FROM split s JOIN category k ON k.id = s.category_id
                    WHERE s.movement_id = m.id AND s.kind = 'expense'
                      AND k.asset_id = :asset)
             ORDER BY m.date, m.time, m.id
            """,
            {"asset": asset_id, "day": day.isoformat()},
        )
        return [dict(row) for row in rows]


class PayBackStore(StoreBase):
    def refund_candidates(self, day: date, amount_cents: int) -> list[dict[str, Any]]:
        """As ExpensesReading.refund_candidates says."""
        with self._connect() as connection:
            return ExpensesReading(connection).refund_candidates(day, amount_cents)

    def refund_candidates_after(
        self, day: date, amount_cents: int
    ) -> list[dict[str, Any]]:
        """As ExpensesReading.refund_candidates_after says."""
        with self._connect() as connection:
            return ExpensesReading(connection).refund_candidates_after(
                day, amount_cents
            )

    def owed_refunds_of_asset(self, asset_id: int, day: date) -> list[dict[str, Any]]:
        """As ExpensesReading.owed_refunds_of_asset says."""
        with self._connect() as connection:
            return ExpensesReading(connection).owed_refunds_of_asset(asset_id, day)
