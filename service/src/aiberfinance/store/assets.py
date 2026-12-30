"""Assets: what the owner holds that pays a rent."""

import sqlite3
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal

from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import _log_change
from aiberfinance.store.movement_reading import DISPLAY_NAME
from aiberfinance.store.movements import COST, REFUNDED
from aiberfinance.store.recurring import CHARGE_OF

# Whether split s, of category c, is income or an expense of the asset :asset, or the refund of
# its category, bar those that count in no total. An income carries its asset; the others are of
# the one their category points to.
_OF_THE_ASSET = """c.counts_in_totals = 1 AND (
                       (s.kind = 'income' AND s.asset_id = :asset)
                    OR c.asset_id = :asset)"""


class AssetsStore(StoreBase):
    def assets(self) -> list[dict[str, Any]]:
        """Every asset: id, name, fixed (permanent, or a category points to it: it
        cannot be removed), the owner's capital_cents and deposit_cents (None until
        written) and loan_balances (date and amount_cents, oldest first), in name order."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            balances = connection.execute(
                "SELECT asset_id, date, amount_cents FROM loan_balance ORDER BY date"
            ).fetchall()
            rows = connection.execute(
                """
                SELECT id, name, capital_cents, deposit_cents,
                       permanent OR EXISTS (SELECT 1 FROM category
                                             WHERE asset_id = asset.id) AS fixed
                  FROM asset ORDER BY name
                """
            )
            by_asset: dict[int, list[dict[str, Any]]] = {}
            for b in balances:
                by_asset.setdefault(b["asset_id"], []).append(
                    {"date": b["date"], "amount_cents": b["amount_cents"]}
                )
            return [
                dict(row)
                | {
                    "fixed": bool(row["fixed"]),
                    "loan_balances": by_asset.get(row["id"], []),
                }
                for row in rows
            ]

    def write_asset_figures(
        self,
        asset_id: int,
        figures: dict[str, int | None],
        *,
        summary: Callable[[str, dict[str, int | None]], str],
        changed_at: datetime,
    ) -> tuple[int, str] | Literal["no_asset", "no_change"]:
        """Write the owner's figures (capital_cents, deposit_cents; None unwrites one) and
        log the change for undo; (change id, summary(asset name, figures)). Nothing is
        logged when no figure differs from what is written: "no_change"."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM asset WHERE id = ?", (asset_id,)
            ).fetchone()
            if row is None:
                return "no_asset"
            if all(row[column] == value for column, value in figures.items()):
                return "no_change"
            # Column names come from the API's own model, never from the caller's text.
            sets = ", ".join(f"{column} = :{column}" for column in figures)
            if sets:
                connection.execute(
                    f"UPDATE asset SET {sets} WHERE id = :id",
                    {**figures, "id": asset_id},
                )
            text = summary(row["name"], figures)
            change = _log_change(
                connection, "asset", text, {"asset": [dict(row)]}, changed_at
            )
            return change, text

    def write_loan_balance(
        self,
        asset_id: int,
        day: str,
        cents: int,
        *,
        summary: Callable[[str], str],
        changed_at: datetime,
    ) -> tuple[int, str] | Literal["no_asset"]:
        """Write the loan balance of a day, replacing the one that day has, and log the
        change for undo: a new entry is logged by its key alone, a replaced one whole."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            asset = connection.execute(
                "SELECT name FROM asset WHERE id = ?", (asset_id,)
            ).fetchone()
            if asset is None:
                return "no_asset"
            old = connection.execute(
                "SELECT * FROM loan_balance WHERE asset_id = ? AND date = ?",
                (asset_id, day),
            ).fetchone()
            connection.execute(
                "INSERT INTO loan_balance (asset_id, date, amount_cents) "
                "VALUES (?, ?, ?) ON CONFLICT (asset_id, date) "
                "DO UPDATE SET amount_cents = excluded.amount_cents",
                (asset_id, day, cents),
            )
            logged = dict(old) if old else {"asset_id": asset_id, "date": day}
            text = summary(asset["name"])
            change = _log_change(
                connection, "loan_balance", text, {"loan_balance": [logged]}, changed_at
            )
            return change, text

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
        (refunded_cents), and whether a yearly payment's rule classifies it. A refund of
        the category is a row too, which cost nothing and lowers the rest.
        """
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                f"""
                SELECT m.date,
                       coalesce({DISPLAY_NAME}, m.merchant, m.contact, m.memo, '')
                         AS name,
                       {COST} AS cents,
                       iif(s.kind = 'expense', s.amount_cents, 0) AS cost_cents,
                       iif(s.kind = 'expense', {REFUNDED}, s.amount_cents)
                         AS refunded_cents,
                       EXISTS (SELECT 1 FROM rule r
                                WHERE r.frequency = 'yearly' AND {CHARGE_OF}) AS yearly
                  FROM split s
                  JOIN movement m ON m.id = s.movement_id
                  JOIN category c ON c.id = s.category_id
                 WHERE c.asset_id = :asset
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
                f"""
                SELECT DISTINCT CAST(substr(m.date, 1, 4) AS INTEGER) AS year
                  FROM split s
                  JOIN movement m ON m.id = s.movement_id
                  JOIN category c ON c.id = s.category_id
                 WHERE {_OF_THE_ASSET}
                 ORDER BY year
                """,
                {"asset": asset_id},
            )
            return [year for (year,) in rows]

    def asset_sheets_by_month(self, asset_id: int) -> dict[str, bool]:
        """Every month ('YYYY-MM') with a movement of the asset, income or expense, and
        whether one of them is a Sheets total."""
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT substr(m.date, 1, 7) AS month, max(m.source = 'sheets')
                  FROM split s
                  JOIN movement m ON m.id = s.movement_id
                  JOIN category c ON c.id = s.category_id
                 WHERE {_OF_THE_ASSET}
                 GROUP BY month
                """,
                {"asset": asset_id},
            )
            return {month: bool(sheets) for month, sheets in rows}

    def asset_account_ids(self, asset_id: int) -> set[int]:
        """The accounts that hold any movement of the asset, income or expense."""
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT DISTINCT m.account_id
                  FROM split s
                  JOIN movement m ON m.id = s.movement_id
                  JOIN category c ON c.id = s.category_id
                 WHERE {_OF_THE_ASSET}
                """,
                {"asset": asset_id},
            )
            return {account for (account,) in rows}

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
