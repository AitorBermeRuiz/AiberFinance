"""A movement that stops being an expense: deleted, or turned into a transfer."""

import sqlite3
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal

from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import _log_change, _rows_of

# Sends the refunds of a movement that stops being an expense back to pending.
type Redirect = Callable[
    [sqlite3.Connection, int, datetime, dict[str, list[dict[str, Any]]]], None
]


class RemovalsStore(StoreBase):
    def delete(
        self,
        movement_id: int,
        *,
        summary: str,
        changed_at: datetime,
        redirect: Redirect,
    ) -> int | None:
        """Delete a movement, with the other side of a transfer, and redirect its
        refunds in one undoable change."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            before = _rows_of(connection, movement_id)
            if not before["movement"]:
                return None
            pair_id = before["movement"][0]["pair_id"]
            if pair_id is not None:
                for table, rows in _rows_of(connection, pair_id).items():
                    before[table] += rows
            if before["movement"][0]["amount_cents"] < 0:
                # The search must no longer see this expense, even before its
                # refunds have moved and the foreign key allows deletion.
                connection.execute(
                    "DELETE FROM split WHERE movement_id = ?", (movement_id,)
                )
            redirect(connection, movement_id, changed_at, before)
            # One statement: each side's pair_id points at the other.
            connection.execute(
                "DELETE FROM movement WHERE id IN (?, ?)", (movement_id, pair_id)
            )
            return _log_change(connection, "delete", summary, before, changed_at)

    def turn_into_transfer(
        self,
        movement_id: int,
        *,
        account_id: int,
        summary: str,
        changed_at: datetime,
        redirect: Redirect,
    ) -> int | Literal["no_movement", "is_transfer"]:
        """Make a movement a transfer side: its splits go, its refunds are redirected
        and the other side is created in that account (ADR 0003), with the opposite
        amount, its date and status; one undoable change."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            before = _rows_of(connection, movement_id)
            if not before["movement"]:
                return "no_movement"
            row = before["movement"][0]
            if row["pair_id"] is not None:
                return "is_transfer"
            # Before redirecting, so the search no longer sees it as an expense.
            connection.execute(
                "DELETE FROM split WHERE movement_id = ?", (movement_id,)
            )
            redirect(connection, movement_id, changed_at, before)
            cursor = connection.execute(
                "INSERT INTO movement (account_id, date, amount_cents, source, status, "
                "pair_id, created_at) VALUES (?, ?, ?, 'created', ?, ?, ?)",
                (
                    account_id,
                    row["date"],
                    -row["amount_cents"],
                    row["status"],
                    movement_id,
                    changed_at.strftime("%Y-%m-%d %H:%M"),
                ),
            )
            before["movement"].append({"id": cursor.lastrowid})  # undo deletes it
            # A transfer is no expense: nothing is expected back from it.
            connection.execute(
                "UPDATE movement SET pair_id = ?, expected_refund_cents = NULL "
                "WHERE id = ?",
                (cursor.lastrowid, movement_id),
            )
            return _log_change(connection, "transfer", summary, before, changed_at)
