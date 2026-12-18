"""Assets: what the owner holds that pays a rent."""

import sqlite3
from typing import Any, Literal

from aiberfinance.store.base import StoreBase
from aiberfinance.store.movement_reading import DISPLAY_NAME
from aiberfinance.store.movements import REFUNDED
from aiberfinance.store.recurring import CHARGE_OF


class AssetsStore(StoreBase):
    def assets(self) -> list[dict[str, Any]]:
        """Every asset: id, name and fixed (permanent, or a category points to it: it
        cannot be removed), in name order."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT id, name,
                       permanent OR EXISTS (SELECT 1 FROM category
                                             WHERE asset_id = asset.id) AS fixed
                  FROM asset ORDER BY name
                """
            )
            return [dict(row) | {"fixed": bool(row["fixed"])} for row in rows]

    def add_asset(self, name: str) -> int | Literal["name_taken"]:
        """Add an asset; its id."""
        with self._connect() as connection, connection:  # the second commits all
            try:
                cursor = connection.execute(
                    "INSERT INTO asset (name) VALUES (?)", (name,)
                )
            except sqlite3.IntegrityError:
                return "name_taken"
            assert cursor.lastrowid is not None
            return cursor.lastrowid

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
        expense split, oldest first: date, the owner's name for it, its cost net of
        refunds (cents), its cost before them (cost_cents), what was paid back
        (refunded_cents), and whether a yearly payment's rule classifies it.
        """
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

    def asset_years(self, asset_id: int) -> list[int]:
        """The years with a movement of the asset, income or expense, oldest first."""
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT DISTINCT CAST(substr(m.date, 1, 4) AS INTEGER) AS year
                  FROM split s
                  JOIN movement m ON m.id = s.movement_id
                  JOIN category c ON c.id = s.category_id
                 WHERE c.counts_in_totals = 1 AND (
                       (s.kind = 'income' AND s.asset_id = :asset)
                    OR (s.kind = 'expense' AND c.asset_id = :asset))
                 ORDER BY year
                """,
                {"asset": asset_id},
            )
            return [year for (year,) in rows]

    def first_income_month(self, asset_id: int) -> str | None:
        """The month ('YYYY-MM') of the asset's first income, pending or confirmed, in
        the categories asset_income reads; None when it has none."""
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT min(substr(m.date, 1, 7))
                  FROM split s
                  JOIN movement m ON m.id = s.movement_id
                  JOIN category c ON c.id = s.category_id
                 WHERE s.kind = 'income' AND s.asset_id = ? AND c.counts_in_totals = 1
                """,
                (asset_id,),
            ).fetchone()
            first: str | None = row[0]
            return first
