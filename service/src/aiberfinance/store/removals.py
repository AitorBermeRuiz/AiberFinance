"""A movement that stops being an expense: deleted, or turned into a transfer."""

import sqlite3
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal

from aiberfinance.store.accounts import card_for_line
from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import (
    Settle,
    _lines_joined_to,
    _log_change,
    _rows_of,
)
from aiberfinance.store.movements import create_other_side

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
        settle: Settle,
    ) -> int | None:
        """Delete a movement, with the other side of a transfer, and redirect its
        refunds, and its category's with no room left, in one undoable change."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            before = remove_movement(connection, movement_id, changed_at, redirect)
            if before is None:
                return None
            settle(connection, changed_at, before)
            return _log_change(connection, "delete", summary, before, changed_at)

    def mark_line(
        self,
        line_id: int,
        kind: Literal["settlement", "topup"],
        *,
        summary: Callable[[dict[str, Any]], str],
        changed_at: datetime,
        redirect: Redirect,
        settle: Settle,
    ) -> (
        tuple[int, str]
        | Literal["no_line", "not_normal", "no_card", "not_its_own", "paired"]
    ):
        """Mark a line as the settlement of the account's credit card or the top-up of
        its virtual card, and delete the movement the line created, in one undoable
        change; its id and its summary (summary says it from the line). Refused when
        there is no such line, it is marked already, the account has no one card of
        that kind, or it is joined to a movement it did not create or to a transfer
        with another bank's movement."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            line = connection.execute(
                "SELECT * FROM statement_line WHERE id = ?", (line_id,)
            ).fetchone()
            if line is None:
                return "no_line"
            if line["kind"] != "normal":
                return "not_normal"
            card = card_for_line(connection, line["account_id"], kind)
            if card is None:
                return "no_card"
            before: dict[str, list[dict[str, Any]]] = {"statement_line": [dict(line)]}
            if line["movement_id"] is not None:
                source = connection.execute(
                    "SELECT source FROM movement WHERE id = ?", (line["movement_id"],)
                ).fetchone()[0]
                if source != "statement":
                    return "not_its_own"
                if pairs_a_real_movement(connection, line["movement_id"]):
                    return "paired"
                before = (
                    remove_movement(
                        connection, line["movement_id"], changed_at, redirect
                    )
                    or before
                )
            connection.execute(
                "UPDATE statement_line SET kind = ?, for_card_id = ?, "
                "movement_id = NULL WHERE id = ?",
                (kind, card, line_id),
            )
            settle(connection, changed_at, before)
            said = summary(dict(line))
            return _log_change(connection, "mark_line", said, before, changed_at), said

    def turn_into_transfer(
        self,
        movement_id: int,
        *,
        account_id: int,
        summary: str,
        changed_at: datetime,
        redirect: Redirect,
        settle: Settle,
    ) -> int | Literal["no_movement", "is_transfer"]:
        """Make a movement a transfer side: its splits go, its refunds are redirected
        and the other side is created in that account (ADR 0003), with the opposite
        amount, its date and status; one undoable change. A captured side whose other
        side was created moves it to another account."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            before = _rows_of(connection, movement_id)
            if not before["movement"]:
                return "no_movement"
            row = before["movement"][0]
            pair = connection.execute(
                "SELECT * FROM movement WHERE id = ?", (row["pair_id"],)
            ).fetchone()
            if pair is not None:
                if (
                    row["source"] == "created"
                    or pair["source"] != "created"
                    or pair["account_id"] == account_id
                ):
                    return "is_transfer"
                before["movement"].append(dict(pair))
            # Before redirecting, so the search no longer sees it as an expense.
            connection.execute(
                "DELETE FROM split WHERE movement_id = ?", (movement_id,)
            )
            redirect(connection, movement_id, changed_at, before)
            created = create_other_side(
                connection,
                movement_id,
                account_id,
                changed_at.strftime("%Y-%m-%d %H:%M"),
            )
            before["movement"].append({"id": created})  # undo deletes it
            if pair is not None:  # unpaired above: nothing points at it any more
                before["statement_line"] = _lines_joined_to(connection, pair["id"])
                connection.execute("DELETE FROM movement WHERE id = ?", (pair["id"],))
            settle(connection, changed_at, before)
            return _log_change(connection, "transfer", summary, before, changed_at)


def pairs_a_real_movement(connection: sqlite3.Connection, movement_id: int) -> bool:
    """Whether the movement is a transfer side whose other side is another bank's real
    movement, not one created for it: removing it would take that one too."""
    return (
        connection.execute(
            "SELECT 1 FROM movement m JOIN movement p ON p.id = m.pair_id "
            "WHERE m.id = ? AND p.source <> 'created'",
            (movement_id,),
        ).fetchone()
        is not None
    )


def remove_movement(
    connection: sqlite3.Connection,
    movement_id: int,
    changed_at: datetime,
    redirect: Redirect,
) -> dict[str, list[dict[str, Any]]] | None:
    """Delete a movement, with the other side of a transfer, and redirect its refunds;
    the rows it touched, for undo, or None when there is no such movement."""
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
        connection.execute("DELETE FROM split WHERE movement_id = ?", (movement_id,))
    redirect(connection, movement_id, changed_at, before)
    before["statement_line"] = _lines_joined_to(connection, movement_id, pair_id)
    # One statement: each side's pair_id points at the other.
    connection.execute(
        "DELETE FROM movement WHERE id IN (?, ?)", (movement_id, pair_id)
    )
    return before
