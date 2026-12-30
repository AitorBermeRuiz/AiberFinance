"""The owner's changes, each logged with the rows it touched, and undoing them."""

import json
import sqlite3
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal

from aiberfinance.store.base import RENTAS, StoreBase

type Claims = Callable[
    [sqlite3.Connection, list[int], datetime, dict[str, list[dict[str, Any]]]], None
]
# Sends back to pending the refunds that a change left with no room in their category.
type Settle = Callable[
    [sqlite3.Connection, datetime, dict[str, list[dict[str, Any]]]], None
]

# The tables a change log entry may hold rows of; their names are spliced into SQL.
UNDOABLE_TABLES = frozenset(
    {
        "rule",
        "movement",
        "split",
        "proposal",
        "statement_line",
        "statement",
        "category",
        "cap",
        "account",
        "card",
        "advance_notice",
        "asset",
        "loan_balance",
    }
)
# The actions that touch categories: undoing one can meet rows added since.
CATEGORY_ACTIONS = frozenset(
    {"add_category", "change_category", "set_cap", "retire_category"}
)


class ChangesStore(StoreBase):
    def confirm(
        self, movement_id: int, *, summary: str, changed_at: datetime, claims: Claims
    ) -> int | Literal["needs_asset"] | None:
        """Confirm a pending movement, and the other side of a transfer with it, and
        log the change for undo; the change id, None when it is not pending, or
        "needs_asset" when an income of it is in Rentas without its asset."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            # The write lock from the start, so nothing changes the row once read.
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM movement WHERE id = ? AND status = 'pending'",
                (movement_id,),
            ).fetchone()
            if row is None:
                return None
            if connection.execute(
                "SELECT 1 FROM split s JOIN category k ON k.id = s.category_id "
                "WHERE s.movement_id = ? AND k.name = ? AND s.asset_id IS NULL",
                (movement_id, RENTAS),
            ).fetchone():
                return "needs_asset"
            pair = connection.execute(
                "SELECT * FROM movement WHERE id = ?", (row["pair_id"],)
            ).fetchall()
            connection.execute(
                "UPDATE movement SET status = 'confirmed' WHERE id IN (?, ?)",
                (movement_id, row["pair_id"]),
            )
            before = {
                "movement": [dict(row), *map(dict, pair)],
                "split": [],
                "proposal": [],
            }
            if row["amount_cents"] > 0:
                claims(connection, [movement_id], changed_at, before)
            return _log_change(connection, "confirm", summary, before, changed_at)

    def expect_refund(
        self,
        movement_id: int,
        *,
        expected_cents: int | None,
        summary: str,
        changed_at: datetime,
    ) -> int | None:
        """Mark a movement expected refund with that amount, or clear the mark with
        None, and log the change for undo; the change id, or None when there is no
        such movement. Pending or confirmed, it stays as it was."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM movement WHERE id = ?", (movement_id,)
            ).fetchone()
            if row is None:
                return None
            connection.execute(
                "UPDATE movement SET expected_refund_cents = ? WHERE id = ?",
                (expected_cents, movement_id),
            )
            before = {"movement": [dict(row)]}
            return _log_change(connection, "expect_refund", summary, before, changed_at)

    def move_to_account(
        self, movement_id: int, *, account_id: int, summary: str, changed_at: datetime
    ) -> int | Literal["no_movement", "transfer", "joined"]:
        """Move a movement to another account as it is, without its card, which is the
        first account's, and log the change for undo. A transfer side, or one a
        statement line of its account joined, stays."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM movement WHERE id = ?", (movement_id,)
            ).fetchone()
            if row is None:
                return "no_movement"
            if row["pair_id"] is not None:
                return "transfer"
            if _lines_joined_to(connection, movement_id):
                return "joined"
            connection.execute(
                "UPDATE movement SET account_id = ?, card_id = NULL WHERE id = ?",
                (account_id, movement_id),
            )
            before = {"movement": [dict(row)]}
            return _log_change(connection, "move", summary, before, changed_at)

    def change(self, change_id: int) -> dict[str, Any] | None:
        """One change log entry without its rows; None when there is no such change."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                "SELECT id, changed_at, action, summary, undone_at FROM change_log "
                "WHERE id = ?",
                (change_id,),
            ).fetchone()
            return dict(row) if row else None

    def recent_changes(self, limit: int) -> list[dict[str, Any]]:
        """The latest change log entries without their rows, newest first."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            # By id: changed_at has minutes only, so changes in one minute would tie.
            rows = connection.execute(
                "SELECT id, changed_at, summary, undone_at IS NOT NULL AS undone, "
                "action = 'undo' AS is_undo "
                "FROM change_log ORDER BY id DESC LIMIT ?",
                (limit,),
            )
            return [dict(row) for row in rows]


def _rows_of(
    connection: sqlite3.Connection, movement_id: int
) -> dict[str, list[dict[str, Any]]]:
    """A movement's rows and those pointing at it, in the order undo restores them.
    The proposals of refunds proposed for it too: deleting it unlinks them."""
    return {
        table: [
            dict(row)
            for row in connection.execute(
                f"SELECT * FROM {table} WHERE {where}",  # literals of this module
                {"id": movement_id},
            )
        ]
        for table, where in (
            ("movement", "id = :id"),
            ("split", "movement_id = :id"),
            ("proposal", "movement_id = :id OR refund_of_id = :id"),
        )
    }


def _lines_joined_to(
    connection: sqlite3.Connection, *movement_ids: int | None
) -> list[dict[str, Any]]:
    """The statement lines joined to these movements, as they are: a change that
    deletes a movement logs them, as deleting it leaves them without one and undo
    joins them again."""
    return [
        dict(row)
        for row in connection.execute(
            "SELECT * FROM statement_line WHERE movement_id IN "
            "(SELECT value FROM json_each(?))",
            (json.dumps(movement_ids),),
        )
    ]


def _rules_collide(connection: sqlite3.Connection) -> bool:
    """Two rules that read the same text, in any case, and the same amount or none:
    either would do what the other does. Expense rules read the merchant; income and
    refund rules the contact, so an income and a refund rule collide too."""
    return bool(
        connection.execute(
            """
            SELECT 1 FROM rule a JOIN rule b ON a.id < b.id
             WHERE (a.kind = 'expense') = (b.kind = 'expense')
               AND casefold(a.match_text) = casefold(b.match_text)
               AND a.amount_cents IS b.amount_cents
             LIMIT 1
            """
        ).fetchone()
    )


class _RulesCollide(Exception):
    pass


def _log_change(
    connection: sqlite3.Connection,
    action: str,
    summary: str,
    before: dict[str, list[dict[str, Any]]],
    changed_at: datetime,
    *,
    expense_id: int | None = None,
) -> int:
    """Log a change with the rows it touched as they were; its id."""
    cursor = connection.execute(
        "INSERT INTO change_log (changed_at, action, summary, before_json) "
        "VALUES (?, ?, ?, ?)",
        (
            changed_at.strftime("%Y-%m-%d %H:%M"),
            action,
            summary,
            json.dumps(
                before if expense_id is None else before | {"expense_id": expense_id}
            ),
        ),
    )
    assert cursor.lastrowid is not None
    return cursor.lastrowid


def _restore(connection: sqlite3.Connection, table: str, row: dict[str, Any]) -> None:
    """Put a row back as it was: an upsert, never a REPLACE, whose delete would
    cascade to the rows that point at it. table is checked by the caller; the
    columns are the table's own, as the log stored them."""
    columns = ", ".join(row)
    updates = ", ".join(f"{column} = excluded.{column}" for column in row)
    connection.execute(
        f"INSERT INTO {table} ({columns}) VALUES ({', '.join('?' * len(row))}) "
        f"ON CONFLICT (id) DO UPDATE SET {updates}",
        tuple(row.values()),
    )
