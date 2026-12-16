"""Statements: the templates that read them, and each uploaded file with its lines."""

import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import _log_change


@dataclass(frozen=True)
class LinesCounted:
    read: int
    already_uploaded: int
    joined: int

    @property
    def without_movement(self) -> int:
        return self.read - self.already_uploaded - self.joined


class StatementsStore(StoreBase):
    def statement_templates(self) -> list[dict[str, Any]]:
        """Every template: id, name and its definition, read from its JSON."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, name, definition FROM statement_template ORDER BY id"
            )
            return [
                {"id": id_, "name": name, "definition": json.loads(definition)}
                for id_, name, definition in rows
            ]

    def statements(self) -> list[dict[str, Any]]:
        """The uploaded files, newest first, with their account's name."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT s.id, s.file_name, a.name AS account, s.covers_until, "
                "s.uploaded_at FROM statement s JOIN account a ON a.id = s.account_id "
                "ORDER BY s.id DESC"
            )
            return [dict(row) for row in rows]

    def import_statement(
        self,
        *,
        account_id: int,
        template_id: int,
        file_name: str,
        covers_until: str,
        lines: list[dict[str, Any]],
        summary: Callable[[LinesCounted], str],
        changed_at: datetime,
    ) -> tuple[int, LinesCounted]:
        """Store a statement and those of its lines not uploaded before, join each new
        line with a movement, and log it all as one undoable change; its id and the
        lines counted. lines: oldest first, each with what statement_line keeps of it
        and the day it joins around (its real day)."""
        moment = changed_at.strftime("%Y-%m-%d %H:%M")
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            statement_id = connection.execute(
                "INSERT INTO statement (account_id, template_id, file_name, "
                "covers_until, uploaded_at) VALUES (?, ?, ?, ?, ?)",
                (account_id, template_id, file_name, covers_until, moment),
            ).lastrowid
            new: list[tuple[int, dict[str, Any]]] = []
            # Lines another upload brought: logged so that one is not undone under them.
            already: list[dict[str, Any]] = []
            for position, line in enumerate(lines, start=1):
                row = line | {
                    "statement_id": statement_id,
                    "account_id": account_id,
                    "card_id": None,
                    "position": position,
                }
                # Not joined yet: a movement taken would make a new line look uploaded.
                cursor = connection.execute(
                    "INSERT INTO statement_line (statement_id, account_id, card_id, "
                    "position, booking_date, value_date, time, text, detail, "
                    "amount_cents, balance_cents, repeat_no) VALUES (:statement_id, "
                    ":account_id, :card_id, :position, :booking_date, :value_date, "
                    "NULL, :text, NULL, :amount_cents, :balance_cents, :repeat_no) "
                    "ON CONFLICT DO NOTHING",
                    row,
                )
                if cursor.rowcount == 1:
                    assert cursor.lastrowid is not None
                    new.append((cursor.lastrowid, row))
                else:
                    already.append(_uploaded_before(connection, row))
            joined = [
                dict(movement)
                for line_id, row in new
                if (movement := _join(connection, line_id, row)) is not None
            ]
            counted = LinesCounted(
                read=len(lines), already_uploaded=len(already), joined=len(joined)
            )
            before = {
                "statement_line": [{"id": line_id} for line_id, _ in new] + already,
                "statement": [{"id": statement_id}],
                "movement": joined,
            }
            change_id = _log_change(
                connection, "upload", summary(counted), before, changed_at
            )
            return change_id, counted


def _uploaded_before(
    connection: sqlite3.Connection, row: dict[str, Any]
) -> dict[str, Any]:
    """The line already stored that row is, as the index line_already_uploaded tells."""
    return dict(
        connection.execute(
            "SELECT * FROM statement_line WHERE account_id = :account_id "
            "AND card_id IS :card_id AND booking_date = :booking_date "
            "AND value_date IS :value_date AND time IS NULL AND text = :text "
            "AND detail IS NULL AND amount_cents = :amount_cents "
            "AND balance_cents IS :balance_cents AND repeat_no = :repeat_no",
            row,
        ).fetchone()
    )


def _join(
    connection: sqlite3.Connection, line_id: int, row: dict[str, Any]
) -> sqlite3.Row | None:
    """Join the line with the movement of its account and card, same direction and
    exact amount, dated within three days of its day and joined to no other line; the
    nearest date first. The movement as it was, or None when none qualifies."""
    movement: sqlite3.Row | None = connection.execute(
        """
        SELECT m.* FROM movement m
         WHERE m.account_id = :account_id
           -- An account statement's line: no card or a debit card, as credit card
           -- purchases are in the card's own file and virtual card ones in none.
           AND (m.card_id IS :card_id
                OR (:card_id IS NULL
                    AND (SELECT kind FROM card WHERE id = m.card_id) = 'debit'))
           AND m.amount_cents = :amount_cents
           AND abs(julianday(m.date) - julianday(:day)) <= 3
           AND NOT EXISTS (SELECT 1 FROM statement_line l WHERE l.movement_id = m.id)
         ORDER BY abs(julianday(m.date) - julianday(:day)), m.id
         LIMIT 1
        """,
        row,
    ).fetchone()
    if movement is not None:
        connection.execute(
            "UPDATE statement_line SET movement_id = ? WHERE id = ?",
            (movement["id"], line_id),
        )
    return movement
