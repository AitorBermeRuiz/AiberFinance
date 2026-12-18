"""Writing the categories: adding, renaming, capping and retiring them, each logged for
undo."""

import sqlite3
from datetime import datetime
from typing import Any, Literal

from aiberfinance.store.assets import RENTAS
from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import _log_change

# Compared in any case, retired ones too: the name column is unique across them.
_NAME_TAKEN = "SELECT 1 FROM category WHERE casefold(name) = casefold(?) AND id <> ?"


class CategoriesStore(StoreBase):
    def category(self, category_id: int) -> dict[str, Any] | None:
        """A category not retired, with whether it is fixed and how it counts; None when
        there is none."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                "SELECT id, name, kind, description, asset_id, counts_in_totals, "
                "permanent OR asset_id IS NOT NULL OR name = ? AS fixed FROM category "
                "WHERE id = ? AND retired_from_month IS NULL",
                (RENTAS, category_id),
            ).fetchone()
            return dict(row) if row else None

    def add_category(
        self,
        *,
        name: str,
        kind: str,
        description: str,
        counts_in_totals: bool = True,
        cap: tuple[str, int] | None,
        summary: str,
        changed_at: datetime,
    ) -> int | Literal["name_taken"]:
        """Add a category, with its cap (from month, cents) if an expense one, and log
        the change for undo; its id."""
        with self._connect() as connection, connection:  # the second commits all
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute(_NAME_TAKEN, (name, 0)).fetchone():
                return "name_taken"
            cursor = connection.execute(
                "INSERT INTO category (name, kind, description, counts_in_totals) "
                "VALUES (?, ?, ?, ?)",
                (name, kind, description, counts_in_totals),
            )
            category_id = cursor.lastrowid
            assert category_id is not None
            caps: list[dict[str, Any]] = []
            if cap:
                from_month, cents = cap
                connection.execute(
                    "INSERT INTO cap (category_id, from_month, amount_cents) "
                    "VALUES (?, ?, ?)",
                    (category_id, from_month, cents),
                )
                caps = [
                    {
                        "id": f"{category_id}:{from_month}",
                        "category_id": category_id,
                        "from_month": from_month,
                    }
                ]
            # The cap first: undo deletes in this order, and a cap points to its category.
            before: dict[str, list[dict[str, Any]]] = {
                "cap": caps,
                "category": [{"id": category_id}],
            }
            return _log_change(connection, "add_category", summary, before, changed_at)

    def change_category(
        self,
        category_id: int,
        *,
        name: str | None,
        description: str | None,
        summary: str,
        changed_at: datetime,
    ) -> int | Literal["no_category", "name_taken"]:
        """Rename or describe a category (None leaves it) and log the change for undo;
        the change id. Its movements, rules and caps point to it by id, so they follow."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            row = _live(connection, category_id)
            if row is None:
                return "no_category"
            if (
                name is not None
                and connection.execute(_NAME_TAKEN, (name, category_id)).fetchone()
            ):
                return "name_taken"
            connection.execute(
                "UPDATE category SET name = ?, description = ? WHERE id = ?",
                (
                    row["name"] if name is None else name,
                    row["description"] if description is None else description,
                    category_id,
                ),
            )
            return _log_change(
                connection,
                "change_category",
                summary,
                {"category": [dict(row)]},
                changed_at,
            )

    def set_category_cap(
        self,
        category_id: int,
        *,
        from_month: str,
        amount_cents: int,
        summary: str,
        changed_at: datetime,
    ) -> int | Literal["no_category", "income"]:
        """Set the cap of an expense category from a month on, replacing the one that
        starts that same month, and log the change for undo; the change id."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            row = _live(connection, category_id)
            if row is None:
                return "no_category"
            if row["kind"] != "expense":
                return "income"
            replaced = connection.execute(
                "SELECT * FROM cap WHERE category_id = ? AND from_month = ?",
                (category_id, from_month),
            ).fetchone()
            connection.execute(
                "INSERT INTO cap (category_id, from_month, amount_cents) "
                "VALUES (?, ?, ?) ON CONFLICT (category_id, from_month) "
                "DO UPDATE SET amount_cents = excluded.amount_cents",
                (category_id, from_month, amount_cents),
            )
            # Only the cap, under an id of its own (a cap has none): a later change to the
            # same month blocks this undo, one to another month or to the category does not.
            before: dict[str, list[dict[str, Any]]] = {
                "cap": [
                    {"id": f"{category_id}:{from_month}"}
                    | (
                        dict(replaced)
                        if replaced
                        else {"category_id": category_id, "from_month": from_month}
                    )
                ],
            }
            return _log_change(connection, "set_cap", summary, before, changed_at)

    def retire_category(
        self,
        category_id: int,
        *,
        into_id: int,
        month: str,
        summary: str,
        changed_at: datetime,
    ) -> (
        int
        | Literal["no_category", "no_target", "fixed", "other_kind", "other_figures"]
    ):
        """Retire a category from this month ('YYYY-MM'): its splits and rules move to
        another of the same kind, its caps stay, and the change is logged for undo; the
        change id."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            row = _live(connection, category_id)
            if row is None:
                return "no_category"
            target = _live(connection, into_id)
            if target is None or into_id == category_id:
                return "no_target"
            if row["permanent"] or row["asset_id"] is not None or row["name"] == RENTAS:
                return "fixed"
            if target["kind"] != row["kind"]:
                return "other_kind"
            # Into the flat, or out of the figures, its expenses would change them.
            if (target["asset_id"], target["counts_in_totals"]) != (
                row["asset_id"],
                row["counts_in_totals"],
            ):
                return "other_figures"
            splits = connection.execute(
                "SELECT * FROM split WHERE category_id = ?", (category_id,)
            ).fetchall()
            rules = connection.execute(
                "SELECT * FROM rule WHERE category_id = ?", (category_id,)
            ).fetchall()
            # Their movements, unchanged: a later change to one blocks this undo.
            movements = connection.execute(
                "SELECT * FROM movement WHERE id IN "
                "(SELECT movement_id FROM split WHERE category_id = ?)",
                (category_id,),
            ).fetchall()
            proposals = connection.execute(
                "SELECT * FROM proposal WHERE category_id = ?", (category_id,)
            ).fetchall()
            for table in ("split", "rule", "proposal"):
                connection.execute(
                    f"UPDATE {table} SET category_id = ? WHERE category_id = ?",  # literals
                    (into_id, category_id),
                )
            connection.execute(
                "UPDATE category SET retired_from_month = ? WHERE id = ?",
                (month, category_id),
            )
            before: dict[str, list[dict[str, Any]]] = {
                "category": [dict(row)],
                "rule": [dict(r) for r in rules],
                "movement": [dict(m) for m in movements],
                "split": [dict(s) for s in splits],
                "proposal": [dict(p) for p in proposals],
            }
            return _log_change(
                connection, "retire_category", summary, before, changed_at
            )


def _live(connection: sqlite3.Connection, category_id: int) -> sqlite3.Row | None:
    row: sqlite3.Row | None = connection.execute(
        "SELECT * FROM category WHERE id = ? AND retired_from_month IS NULL",
        (category_id,),
    ).fetchone()
    return row
