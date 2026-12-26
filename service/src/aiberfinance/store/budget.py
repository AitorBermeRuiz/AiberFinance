"""Categories, and what each one has spent in a month."""

import sqlite3
from typing import Any

from aiberfinance.store.base import RENTAS, StoreBase
from aiberfinance.store.movements import REFUNDED

# The expenses and the income of month_totals, for a query that picks the months.
# The join leaves refund splits out: REFUNDED takes them off their expense.
_TOTALS = f"""
       ifnull(sum(CASE WHEN s.kind = 'expense' AND c.asset_id IS NULL
                       THEN s.amount_cents - {REFUNDED} END), 0),
       ifnull(sum(CASE WHEN s.kind = 'income' THEN s.amount_cents
                       WHEN c.asset_id IS NOT NULL
                       THEN {REFUNDED} - s.amount_cents END), 0)
  FROM split s
  JOIN movement m ON m.id = s.movement_id
  JOIN category c ON c.id = s.category_id
 WHERE c.counts_in_totals = 1
"""

# Whether the month :month ('YYYY-MM') holds a Sheets total.
_IS_SHEETS_MONTH = """EXISTS (SELECT 1 FROM movement WHERE source = 'sheets'
                                          AND substr(date, 1, 7) = :month)"""


class BudgetStore(StoreBase):
    def categories(self) -> list[dict[str, Any]]:
        """The categories not retired, expense ones first, each kind in name order with
        the permanent one (Otros, Otros ingresos) last."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT id, name, kind, description, "
                "permanent OR asset_id IS NOT NULL OR name = ? AS fixed, "
                "asset_id IS NOT NULL AS has_asset, counts_in_totals FROM category "
                "WHERE retired_from_month IS NULL ORDER BY kind, permanent, name",
                (RENTAS,),
            )
            return [dict(row) for row in rows]

    def caps(self, month: str) -> dict[str, int]:
        """The cap of each expense category that has one in this month ('YYYY-MM'): its
        row with the latest from_month not after it, while it is not retired. In a month
        with a Sheets total only an asset's category has one: the flat's movements can be
        real beside it."""
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT c.name, (SELECT p.amount_cents FROM cap p
                                 WHERE p.category_id = c.id AND p.from_month <= :month
                                 ORDER BY p.from_month DESC LIMIT 1)
                  FROM category c
                 WHERE c.kind = 'expense'
                   AND (c.retired_from_month IS NULL OR c.retired_from_month > :month)
                   AND (c.asset_id IS NOT NULL OR NOT {_IS_SHEETS_MONTH})
                """,
                {"month": month},
            )
            return {name: cap for name, cap in rows if cap is not None}

    def set_cap(self, category: str, from_month: str, amount_cents: int) -> None:
        """The cap of an expense category from this month ('YYYY-MM') on."""
        with self._connect() as connection, connection:  # the inner one commits
            connection.execute(
                "INSERT INTO cap (category_id, from_month, amount_cents) "
                "VALUES ((SELECT id FROM category WHERE name = ?), ?, ?)",
                (category, from_month, amount_cents),
            )

    def spent_by_category(self, month: str) -> list[dict[str, Any]]:
        """Every personal expense category with what its expenses dated in this month
        ('YYYY-MM') cost once their refunds are taken off, whenever those arrive;
        pending or confirmed, both. Otros last. Like month_totals, a category pointing
        to an asset or counting in nothing is left out, so they add up to its expenses."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            # A correlated sum: a join would let splits of other months in.
            rows = connection.execute(
                f"""
                SELECT c.name AS category,
                       (SELECT ifnull(sum(s.amount_cents - {REFUNDED}), 0)
                          FROM split s JOIN movement m ON m.id = s.movement_id
                         WHERE s.category_id = c.id AND s.kind = 'expense'
                           AND substr(m.date, 1, 7) = :month
                       ) AS spent_cents
                  FROM category c
                 WHERE c.kind = 'expense'
                   AND c.counts_in_totals = 1 AND c.asset_id IS NULL
                   AND (c.retired_from_month IS NULL OR c.retired_from_month > :month)
                 ORDER BY c.permanent, c.name
                """,
                {"month": month},
            )
            return [dict(row) for row in rows]

    def personal_expense_categories(self) -> list[tuple[str, bool]]:
        """Every personal expense category as (name, retired), retired ones too, Otros
        last: the rows the Year view can show."""
        with self._connect() as connection:
            return [
                (name, retired)
                for name, retired in connection.execute(
                    """
                    SELECT name, retired_from_month IS NOT NULL FROM category
                     WHERE kind = 'expense' AND counts_in_totals = 1
                       AND asset_id IS NULL
                     ORDER BY permanent, name
                    """
                )
            ]

    def spent_by_category_and_month(
        self, first_month: str, last_month: str
    ) -> dict[tuple[str, str], int]:
        """What each personal expense category cost in each month ('YYYY-MM') from the
        first to the last, refunds taken off, as spent_by_category counts it; retired
        categories too. Only the pairs with an expense appear."""
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT c.name, substr(m.date, 1, 7) AS month,
                       sum(s.amount_cents - {REFUNDED})
                  FROM split s
                  JOIN movement m ON m.id = s.movement_id
                  JOIN category c ON c.id = s.category_id
                 WHERE s.kind = 'expense' AND c.counts_in_totals = 1
                   AND c.asset_id IS NULL
                   AND month BETWEEN :first AND :last
                 GROUP BY c.name, month
                """,
                {"first": first_month, "last": last_month},
            )
            return {(name, month): cents for name, month, cents in rows}

    def cap_history(self) -> dict[str, list[tuple[str, int]]]:
        """Every cap row of each category, retired ones too, as (from month, cents),
        oldest first."""
        with self._connect() as connection:
            history: dict[str, list[tuple[str, int]]] = {}
            for name, from_month, cents in connection.execute(
                """
                SELECT c.name, p.from_month, p.amount_cents
                  FROM cap p JOIN category c ON c.id = p.category_id
                 ORDER BY c.name, p.from_month
                """
            ):
                history.setdefault(name, []).append((from_month, cents))
            return history

    def movement_years(self) -> list[int]:
        """The years with a movement, oldest first."""
        with self._connect() as connection:
            return [
                year
                for (year,) in connection.execute(
                    "SELECT DISTINCT CAST(substr(date, 1, 4) AS INTEGER) AS year "
                    "FROM movement ORDER BY year"
                )
            ]

    def sheets_by_month(self) -> dict[str, bool]:
        """Every month ('YYYY-MM') with a movement, and whether it holds a Sheets total."""
        with self._connect() as connection:
            return {
                month: bool(sheets)
                for month, sheets in connection.execute(
                    "SELECT substr(date, 1, 7) AS month, max(source = 'sheets') "
                    "FROM movement GROUP BY month"
                )
            }

    def is_sheets_month(self, month: str) -> bool:
        """Whether the month ('YYYY-MM') holds a Sheets total."""
        with self._connect() as connection:
            [found] = connection.execute(
                f"SELECT {_IS_SHEETS_MONTH}", {"month": month}
            ).fetchone()
            return bool(found)

    def to_review(self, month: str) -> dict[str, tuple[int, int]]:
        """Per category, what is left of its pending expenses dated in this month
        ('YYYY-MM') once their refunds (pending too) are taken off, and how many they
        are. Only categories with a pending expense appear."""
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT c.name, sum(s.amount_cents - {REFUNDED}), count(DISTINCT m.id)
                  FROM split s
                  JOIN movement m ON m.id = s.movement_id
                  JOIN category c ON c.id = s.category_id
                 WHERE s.kind = 'expense' AND m.status = 'pending'
                   AND substr(m.date, 1, 7) = :month
                 GROUP BY c.name
                """,
                {"month": month},
            )
            return {name: (net, count) for name, net, count in rows}

    def pending_expense_count(self, month: str) -> int:
        """How many personal expenses dated in this month ('YYYY-MM') are still pending:
        the ones spent_by_category counts, whichever category they are in."""
        with self._connect() as connection:
            [count] = connection.execute(
                """
                SELECT count(DISTINCT m.id)
                  FROM split s
                  JOIN movement m ON m.id = s.movement_id
                  JOIN category c ON c.id = s.category_id
                 WHERE s.kind = 'expense' AND m.status = 'pending'
                   AND substr(m.date, 1, 7) = :month
                   AND c.counts_in_totals = 1 AND c.asset_id IS NULL
                """,
                {"month": month},
            ).fetchone()
            return int(count)

    def spent_by_day(self, month: str) -> dict[str, int]:
        """What the personal expenses of each day of this month ('YYYY-MM') with any
        cost once their refunds are taken off, whenever those arrive; the same expenses
        as spent_by_category."""
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT m.date, sum(s.amount_cents - {REFUNDED})
                  FROM split s
                  JOIN movement m ON m.id = s.movement_id
                  JOIN category c ON c.id = s.category_id
                 WHERE s.kind = 'expense' AND substr(m.date, 1, 7) = :month
                   AND c.counts_in_totals = 1 AND c.asset_id IS NULL
                 GROUP BY m.date
                """,
                {"month": month},
            )
            return dict(rows.fetchall())

    def income_by_category(self, month: str) -> list[tuple[str, str | None, int]]:
        """The income splits dated in this month ('YYYY-MM'), pending or confirmed, as
        (category, asset, cents): the asset only on rent income. Rows of a category
        counting in nothing are left out, as in month_totals."""
        with self._connect() as connection:
            return connection.execute(
                """
                SELECT c.name, a.name, sum(s.amount_cents)
                  FROM split s
                  JOIN movement m ON m.id = s.movement_id
                  JOIN category c ON c.id = s.category_id
                  LEFT JOIN asset a ON a.id = s.asset_id
                 WHERE s.kind = 'income' AND substr(m.date, 1, 7) = :month
                   AND c.counts_in_totals = 1
                 GROUP BY c.name, a.name
                 ORDER BY c.name, a.name
                """,
                {"month": month},
            ).fetchall()

    def rent_category_by_asset(self) -> dict[str, str]:
        """Each asset's income category, by identity: the one its latest rent split went
        to (a rename or a merge follows), else the one its latest income rule points to.
        An asset with neither is missing."""
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT a.name,
                       coalesce(
                         (SELECT c.name FROM split s
                            JOIN movement m ON m.id = s.movement_id
                            JOIN category c ON c.id = s.category_id
                           WHERE s.asset_id = a.id AND s.kind = 'income'
                           ORDER BY m.date DESC, s.id DESC LIMIT 1),
                         (SELECT k.name FROM rule r
                            JOIN category k ON k.id = r.category_id
                           WHERE r.asset_id = a.id AND r.kind = 'income'
                           ORDER BY r.id DESC LIMIT 1))
                  FROM asset a
                """
            )
            return {asset: category for asset, category in rows if category}

    def paid_by_asset(self, month: str) -> dict[str, int]:
        """What each asset's expenses dated in this month ('YYYY-MM') cost once their
        refunds are taken off: the part of its result that goes out."""
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT a.name, sum(s.amount_cents - {REFUNDED})
                  FROM split s
                  JOIN movement m ON m.id = s.movement_id
                  JOIN category c ON c.id = s.category_id
                  JOIN asset a ON a.id = c.asset_id
                 WHERE s.kind = 'expense' AND substr(m.date, 1, 7) = :month
                   AND c.counts_in_totals = 1
                 GROUP BY a.name
                """,
                {"month": month},
            )
            return dict(rows.fetchall())

    def month_totals(self, month: str) -> tuple[int, int]:
        """What the personal expenses dated in this month ('YYYY-MM') cost once their
        refunds are taken off, and the income dated in it: pending or confirmed, both.
        A category pointing to an asset is out of the expenses, and the income has the
        asset's result instead of the rent (ADR 0006): rent minus what the asset's
        expenses cost once their refunds are taken off, below zero too. A category
        counting in nothing is left out, and a transfer has no splits."""
        with self._connect() as connection:
            [expenses, income] = connection.execute(
                f"SELECT {_TOTALS} AND substr(m.date, 1, 7) = :month",
                {"month": month},
            ).fetchone()
            return expenses, income


def totals_of_every_month(
    connection: sqlite3.Connection,
) -> list[tuple[str, int, int]]:
    """Each month with a movement that counts, as (month, expenses, income), both as
    month_totals gives them. On a connection, so that a copy is read like the store."""
    return connection.execute(
        f"SELECT substr(m.date, 1, 7) AS month, {_TOTALS} GROUP BY month ORDER BY month"
    ).fetchall()
