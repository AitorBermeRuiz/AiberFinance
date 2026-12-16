"""Categories, and what each one has spent in a month."""

import sqlite3
from typing import Any

from aiberfinance.store.base import StoreBase
from aiberfinance.store.movements import REFUNDED


class BudgetStore(StoreBase):
    def categories(self) -> list[dict[str, Any]]:
        """The categories not retired, expense ones first, each kind in name order with
        the permanent one (Otros, Otros ingresos) last."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT name, kind, description FROM category "
                "WHERE retired_from_month IS NULL ORDER BY kind, permanent, name"
            )
            return [dict(row) for row in rows]

    def caps(self, month: str) -> dict[str, int]:
        """The cap of each expense category that has one in this month ('YYYY-MM'): its
        row with the latest from_month not after it, while it is not retired."""
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT c.name, (SELECT p.amount_cents FROM cap p
                                 WHERE p.category_id = c.id AND p.from_month <= :month
                                 ORDER BY p.from_month DESC LIMIT 1)
                  FROM category c
                 WHERE c.kind = 'expense'
                   AND (c.retired_from_month IS NULL OR c.retired_from_month > :month)
                """,
                {"month": month},
            )
            return {name: cap for name, cap in rows if cap is not None}

    def spent_by_category(self, month: str) -> list[dict[str, Any]]:
        """Every expense category with what its expenses dated in this month
        ('YYYY-MM') cost once their refunds are taken off, whenever those arrive;
        pending or confirmed, both. Otros last."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            # A correlated sum: a join would let splits of other months in.
            rows = connection.execute(
                f"""
                SELECT c.name AS category,
                       (SELECT ifnull(sum(s.amount_cents - {REFUNDED}), 0)
                          FROM split s JOIN movement m ON m.id = s.movement_id
                         WHERE s.category_id = c.id AND s.kind = 'expense'
                           AND substr(m.date, 1, 7) = :month) AS spent_cents
                  FROM category c
                 WHERE c.kind = 'expense'
                 ORDER BY c.permanent, c.name
                """,
                {"month": month},
            )
            return [dict(row) for row in rows]

    def month_totals(self, month: str) -> tuple[int, int]:
        """What the personal expenses dated in this month ('YYYY-MM') cost once their
        refunds are taken off, and the income dated in it without rent: pending or
        confirmed, both. A category pointing to an asset, or counting in nothing, is
        left out, and a transfer has no splits. The asset's result is not added yet:
        assets come in a later milestone."""
        with self._connect() as connection:
            [expenses, income] = connection.execute(
                f"""
                SELECT ifnull(sum(CASE WHEN s.kind = 'expense'
                                       THEN s.amount_cents - {REFUNDED} END), 0),
                       ifnull(sum(CASE WHEN s.kind = 'income' AND s.asset_id IS NULL
                                       THEN s.amount_cents END), 0)
                  FROM split s
                  JOIN movement m ON m.id = s.movement_id
                  JOIN category c ON c.id = s.category_id
                 WHERE substr(m.date, 1, 7) = :month
                   AND c.counts_in_totals = 1 AND c.asset_id IS NULL
                """,
                {"month": month},
            ).fetchone()
            return expenses, income
