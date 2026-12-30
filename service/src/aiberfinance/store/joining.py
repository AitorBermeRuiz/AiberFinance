"""Joining by hand: the owner joins a movement with the statement line the code did not
join it to."""

import sqlite3
from datetime import datetime
from typing import Any, Literal

from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import Settle, _log_change
from aiberfinance.store.line_joining import _refresh
from aiberfinance.store.removals import (
    Redirect,
    pairs_a_real_movement,
    remove_movement,
)
from aiberfinance.store.statements import _first_of_each

type NotJoined = Literal[
    "no_movement", "no_line", "has_line", "line_taken", "paired", "mismatch", "amount"
]


class JoiningStore(StoreBase):
    def statement_line(self, line_id: int) -> dict[str, Any] | None:
        """A statement line with the bank of its file; None when there is none."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                "SELECT l.*, t.definition ->> 'bank' AS bank FROM statement_line l "
                "JOIN statement s ON s.id = l.statement_id "
                "JOIN statement_template t ON t.id = s.template_id WHERE l.id = ?",
                (line_id,),
            ).fetchone()
            return dict(row) if row else None

    def join_by_hand(
        self,
        movement_id: int,
        line: dict[str, Any],
        *,
        summary: str,
        changed_at: datetime,
        redirect: Redirect,
        settle: Settle,
        dry_run: bool = False,
    ) -> int | NotJoined:
        """Join the movement with the line as an upload would (_refresh), and delete
        the movement the line brought, if it did, in one undoable change. line: as
        import_statement takes them, with its id. Refused when the movement has a
        line, the line has another movement or a transfer with another bank's, they differ in account or direction, or
        in amount for a movement whose amount cannot be corrected: a transfer side or
        one in parts."""
        moment = changed_at.strftime("%Y-%m-%d %H:%M")
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            movement = connection.execute(
                "SELECT * FROM movement WHERE id = ?", (movement_id,)
            ).fetchone()
            if movement is None:
                return "no_movement"
            stored = connection.execute(
                "SELECT l.*, m.source FROM statement_line l "
                "LEFT JOIN movement m ON m.id = l.movement_id WHERE l.id = ?",
                (line["id"],),
            ).fetchone()
            if stored is None or stored["kind"] != "normal":
                return "no_line"
            if connection.execute(
                "SELECT 1 FROM statement_line WHERE movement_id = ?", (movement_id,)
            ).fetchone():
                return "has_line"
            # Only the movement the line brought gives way to the owner's choice.
            if stored["movement_id"] is not None and stored["source"] != "statement":
                return "line_taken"
            if stored["movement_id"] is not None and pairs_a_real_movement(
                connection, stored["movement_id"]
            ):
                return "paired"
            if stored["account_id"] != movement["account_id"] or (
                (stored["amount_cents"] < 0) != (movement["amount_cents"] < 0)
            ):
                return "mismatch"
            (splits,) = connection.execute(
                "SELECT count(*) FROM split WHERE movement_id = ?", (movement_id,)
            ).fetchone()
            if stored["amount_cents"] != movement["amount_cents"] and (
                movement["pair_id"] is not None or splits != 1
            ):
                return "amount"
            removed: dict[str, list[dict[str, Any]]] = {}
            if stored["movement_id"] is not None:
                removed = (
                    remove_movement(
                        connection, stored["movement_id"], changed_at, redirect
                    )
                    or {}
                )
            line_row = dict(stored)
            del line_row["source"]  # the movement's, read alongside
            connection.execute(
                "UPDATE statement_line SET movement_id = ? WHERE id = ?",
                (movement_id, line["id"]),
            )
            refreshed: dict[str, list[dict[str, Any]]] = {"split": [], "proposal": []}
            _refresh(connection, dict(movement), line, moment, refreshed)
            settled: dict[str, list[dict[str, Any]]] = {}
            settle(connection, changed_at, settled)
            # The movement the line brought first, as delete logs it; then the line and
            # the movement as they were, which separating reads back.
            before = _first_of_each(
                removed,
                {"statement_line": [line_row], "movement": [dict(movement)]},
                refreshed,
                settled,
            )
            change_id = _log_change(connection, "join", summary, before, changed_at)
            if dry_run:
                connection.rollback()
            return change_id
