"""Assets: what the owner holds that pays a rent."""

import sqlite3
from typing import Any

from aiberfinance.store.base import StoreBase
from aiberfinance.store.movement_reading import DISPLAY_NAME
from aiberfinance.store.movements import REFUNDED
from aiberfinance.store.recurring import CHARGE_OF


class AssetsStore(StoreBase):
    def assets(self) -> list[dict[str, Any]]:
        """Every asset: id and name, in name order."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute("SELECT id, name FROM asset ORDER BY name")
            return [dict(row) for row in rows]

    def asset_name(self, asset_id: int) -> str | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT name FROM asset WHERE id = ?", (asset_id,)
            ).fetchone()
            return row[0] if row else None

    def asset_income(self, asset_id: int, month: str) -> list[dict[str, Any]]:
        """The asset's income splits dated in this month ('YYYY-MM'), pending or
        confirmed: date, category and cents, oldest first. Categories counting in
        nothing are left out, as in the month's totals."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT m.date, c.name AS category, s.amount_cents AS cents
                  FROM split s
                  JOIN movement m ON m.id = s.movement_id
                  JOIN category c ON c.id = s.category_id
                 WHERE s.kind = 'income' AND s.asset_id = :asset
                   AND substr(m.date, 1, 7) = :month AND c.counts_in_totals = 1
                 ORDER BY m.date, m.id, s.id
                """,
                {"asset": asset_id, "month": month},
            )
            return [dict(row) for row in rows]

    def asset_expenses(self, asset_id: int, month: str) -> list[dict[str, Any]]:
        """What the asset's categories spent in this month ('YYYY-MM'), one row per
        expense split, oldest first: date, the owner's name for it, what it cost net of
        its refunds, what it cost before them, what was paid back of it, and whether a yearly payment's rule classifies it."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                f"""
                SELECT m.date,
                       coalesce({DISPLAY_NAME}, m.merchant, m.contact, m.memo, '')
                         AS name,
                       s.amount_cents - {REFUNDED} AS cents,
                       s.amount_cents AS cost_cents, {REFUNDED} AS refunded_cents,
                       EXISTS (SELECT 1 FROM rule r
                                WHERE r.frequency = 'yearly' AND {CHARGE_OF}) AS yearly
                  FROM split s
                  JOIN movement m ON m.id = s.movement_id
                  JOIN category c ON c.id = s.category_id
                 WHERE s.kind = 'expense' AND c.asset_id = :asset
                   AND substr(m.date, 1, 7) = :month AND c.counts_in_totals = 1
                 ORDER BY m.date, m.id, s.id
                """,
                {"asset": asset_id, "month": month},
            )
            return [dict(row) for row in rows]

    def asset_category_names(self, asset_id: int) -> set[str]:
        """The categories that point to this asset: what it pays."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT name FROM category WHERE asset_id = ?", (asset_id,)
            )
            return {name for (name,) in rows}

    def assets_without_rent(self, month: str) -> list[str]:
        """The assets with no income dated in this month ('YYYY-MM'), pending or
        confirmed: the ones whose rent has not come."""
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT a.name FROM asset a
                 WHERE NOT EXISTS (
                   SELECT 1 FROM split s JOIN movement m ON m.id = s.movement_id
                    WHERE s.asset_id = a.id AND s.kind = 'income'
                      AND substr(m.date, 1, 7) = ?)
                 ORDER BY a.name
                """,
                (month,),
            )
            return [name for (name,) in rows]
