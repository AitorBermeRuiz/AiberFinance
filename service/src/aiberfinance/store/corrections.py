"""The owner's correction of a movement's splits."""

import sqlite3
from datetime import datetime
from typing import Literal, NamedTuple

from aiberfinance.store.base import StoreBase
from aiberfinance.store.category_room import net_spent
from aiberfinance.store.changes import (
    Claims,
    Settle,
    _lines_joined_to,
    _log_change,
    _rows_of,
)
from aiberfinance.store.searches import CONFIRMED_BESIDES, CONFIRMED_BESIDES_IT


class ChosenSplit(NamedTuple):
    """A part the owner chose: a category of the movement's direction (an expense's for
    money out, an income's for money in, with its asset if rent), the expense it pays
    back, or the expense category it pays back when no one expense is known."""

    amount_cents: int
    category: str | None = None
    asset: str | None = None
    refund_of: int | None = None
    refund_category: str | None = None


class NoRoomInCategory(NamedTuple):
    """The part at that position pays back more than its category has left that month."""

    part: int
    category: str
    month: str
    left_cents: int


class CorrectionsStore(StoreBase):
    def choose_split(
        self,
        movement_id: int,
        *,
        parts: list[ChosenSplit],
        note: str | None,
        claims: Claims,
        settle: Settle,
        summary: str,
        changed_at: datetime,
    ) -> (
        int
        | Literal["no_movement", "transfer"]
        | NoRoomInCategory
        | tuple[
            Literal[
                "no_category",
                "no_expense_category",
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
        the change id, or what is wrong with a part and its index. An expense, and the
        category of what is paid back in its month, need that much left besides what
        this payment paid of them and what is only proposed, which gives way. What an
        expense's correction leaves with no room goes back to pending.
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
            # What the parts before take of each category's month.
            taken: dict[tuple[int, str], int] = {}
            for index, part in enumerate(parts):
                cents, category, asset, refund_of, refund_category = part
                if refund_category is not None:
                    paid_back = connection.execute(
                        "SELECT k.id, k.name, k.retired_from_month, "
                        "substr(m.date, 1, 7) AS month FROM category k, movement m "
                        "WHERE k.name = ? AND k.kind = 'expense' AND m.id = ?",
                        (refund_category, movement_id),
                    ).fetchone()
                    if paid_back is None:
                        return "no_expense_category", index
                    if paid_back["retired_from_month"] is not None:
                        return "retired_category", index
                    splits.append((cents, "refund", paid_back["id"], None, None))
                elif refund_of is None:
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
                else:
                    paid_back = connection.execute(
                        f"""
                        SELECT k.id, k.name, substr(m.date, 1, 7) AS month,
                               -m.amount_cents - {CONFIRMED_BESIDES} AS left
                          FROM movement m
                          JOIN split s ON s.movement_id = m.id AND s.kind = 'expense'
                          JOIN category k ON k.id = s.category_id
                         WHERE m.id = :expense
                        """,
                        {"payment": movement_id, "expense": refund_of},
                    ).fetchone()
                    if paid_back is None:
                        return "no_expense", index
                    if paid_back["left"] < cents:
                        return "does_not_fit", index
                    splits.append((cents, "refund", None, refund_of, None))
                key = paid_back["id"], paid_back["month"]
                [left] = connection.execute(
                    "SELECT " + net_spent(":category", ":month", CONFIRMED_BESIDES_IT),
                    {"payment": movement_id, "category": key[0], "month": key[1]},
                ).fetchone()
                left -= taken.get(key, 0)
                if left < cents:
                    return NoRoomInCategory(index, paid_back["name"], key[1], left)
                taken[key] = taken.get(key, 0) + cents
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
            settle(connection, changed_at, before)
            return _log_change(connection, "correct", summary, before, changed_at)
