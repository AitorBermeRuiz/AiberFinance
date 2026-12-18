"""The owner's correction of a movement's splits."""

import sqlite3
from datetime import datetime
from typing import Literal

from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import (
    Claims,
    _lines_joined_to,
    _log_change,
    _rows_of,
)
from aiberfinance.store.searches import CONFIRMED_BESIDES


class CorrectionsStore(StoreBase):
    def choose_split(
        self,
        movement_id: int,
        *,
        parts: list[tuple[str | None, int | None, int, str | None]],
        note: str | None,
        claims: Claims,
        summary: str,
        changed_at: datetime,
    ) -> (
        int
        | Literal["no_movement", "transfer"]
        | tuple[
            Literal[
                "no_category",
                "retired_category",
                "no_asset",
                "no_expense",
                "does_not_fit",
            ],
            int,
        ]
    ):
        """Make the splits of a movement the parts the owner chose and confirm the
        movement with the owner's note, pending or not, logging the change for undo;
        the change id, or what is wrong with a part and its index. Each part is
        (category, refund_of, amount_cents, asset): a category of the movement's direction,
        expense for money out and income for money in, or refund_of: the expense it
        pays back, which needs that much left besides what this payment paid of it.
        A captured transfer side stops being one: its created side is removed."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            found = connection.execute(
                "SELECT amount_cents, source, pair_id FROM movement WHERE id = ?",
                (movement_id,),
            ).fetchone()
            if found is None:
                return "no_movement"
            pair = connection.execute(
                "SELECT source FROM movement WHERE id = ?", (found["pair_id"],)
            ).fetchone()
            # Only a captured side whose other side was created stops being one.
            if pair is not None and (
                found["source"] == "created" or pair["source"] != "created"
            ):
                return "transfer"
            kind = "expense" if found["amount_cents"] < 0 else "income"
            splits: list[tuple[int, str, int | None, int | None, int | None]] = []
            for index, (category, refund_of, cents, asset) in enumerate(parts):
                if refund_of is None:
                    chosen = connection.execute(
                        "SELECT id, retired_from_month FROM category "
                        "WHERE name = ? AND kind = ?",
                        (category, kind),
                    ).fetchone()
                    if chosen is None:
                        return "no_category", index
                    if chosen["retired_from_month"] is not None:
                        return "retired_category", index
                    asset_id = None
                    if asset is not None:
                        owned = connection.execute(
                            "SELECT id FROM asset WHERE name = ?", (asset,)
                        ).fetchone()
                        if owned is None:
                            return "no_asset", index
                        asset_id = owned["id"]
                    splits.append((cents, kind, chosen["id"], None, asset_id))
                    continue
                expense = connection.execute(
                    f"""
                    SELECT -m.amount_cents - {CONFIRMED_BESIDES} AS left
                      FROM movement m
                      JOIN split s ON s.movement_id = m.id AND s.kind = 'expense'
                     WHERE m.id = :expense
                    """,
                    {"payment": movement_id, "expense": refund_of},
                ).fetchone()
                if expense is None:
                    return "no_expense", index
                if expense["left"] < cents:
                    return "does_not_fit", index
                splits.append((cents, "refund", None, refund_of, None))
            before = _rows_of(connection, movement_id)
            if pair is not None:
                before["movement"] += _rows_of(connection, found["pair_id"])["movement"]
                before["statement_line"] = _lines_joined_to(
                    connection, found["pair_id"]
                )
                connection.execute(
                    "UPDATE movement SET pair_id = NULL WHERE id = ?", (movement_id,)
                )
                connection.execute(
                    "DELETE FROM movement WHERE id = ?", (found["pair_id"],)
                )
            connection.execute(
                "DELETE FROM split WHERE movement_id = ?", (movement_id,)
            )
            for split in splits:
                cursor = connection.execute(
                    "INSERT INTO split (movement_id, amount_cents, kind, category_id, "
                    "refund_of_id, asset_id) VALUES (?, ?, ?, ?, ?, ?)",
                    (movement_id, *split),
                )
                # Logged by its id alone, undo deletes it: this change created it.
                before["split"].append({"id": cursor.lastrowid})
            connection.execute(
                "UPDATE movement SET status = 'confirmed', note = ? WHERE id = ?",
                (note, movement_id),
            )
            if kind == "income":
                claims(connection, [movement_id], changed_at, before)
            return _log_change(connection, "correct", summary, before, changed_at)
