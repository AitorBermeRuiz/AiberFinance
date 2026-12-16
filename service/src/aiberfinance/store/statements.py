"""Statements: the templates that read them, and each uploaded file with its lines."""

import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any, Protocol

from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import _log_change
from aiberfinance.store.incoming_rules import Proposed
from aiberfinance.store.movements import insert_movement

if TYPE_CHECKING:
    from aiberfinance.store import Store
    from aiberfinance.store.refund_rules import Search


class LineProposed(Proposed, Protocol):
    """What the code proposes for a line's new movement, as the domain's Proposal."""

    @property
    def ai(self) -> str | None: ...


@dataclass(frozen=True)
class LinesCounted:
    read: int
    already_uploaded: int
    joined: int
    created: list[int]  # the movements created from lines that joined none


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

    def lines_to_create(
        self, account_id: int, lines: list[dict[str, Any]]
    ) -> list[int]:
        """The indexes of the lines neither uploaded before nor with a movement to
        join: those an upload would now create a movement for, to propose before it.
        lines: as import_statement takes them."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = (
                line | {"account_id": account_id, "card_id": None} for line in lines
            )
            return [
                n
                for n, row in enumerate(rows)
                if _uploaded_before(connection, row) is None
                and _to_join(connection, row) is None
            ]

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
        propose: "Callable[[Store, dict[str, Any]], LineProposed]",
        propose_payment: "Search",
    ) -> tuple[int, LinesCounted]:
        """Store a statement and those of its lines not uploaded before, join each new
        line with a movement or else create one, source 'statement', as propose
        classifies it, and log it all as one undoable change; its id and the lines
        counted. lines: oldest first, each with what statement_line keeps of it, the
        day it joins around (its real day) and, under 'movement', what a movement
        made from it holds: card_id, day, merchant, contact and memo. As a notice's
        movement does, each new one has the pending payments it may concern searched
        again with propose_payment."""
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
                    stored = _uploaded_before(connection, row)
                    assert stored is not None  # the line the insert collided with
                    already.append(stored)
            joined: list[dict[str, Any]] = []
            unjoined: list[tuple[int, dict[str, Any]]] = []
            for line_id, row in new:  # all joins first: a created movement joins none
                movement = _join(connection, line_id, row)
                if movement is None:
                    unjoined.append((line_id, row))
                else:
                    joined.append(dict(movement))
            searched: dict[str, list[dict[str, Any]]] = {
                "movement": [],
                "split": [],
                "proposal": [],
            }
            created = [
                _create(
                    connection,
                    line_id,
                    row,
                    propose,
                    propose_payment,
                    searched,
                    changed_at,
                )
                for line_id, row in unjoined
            ]
            counted = LinesCounted(
                read=len(lines),
                already_uploaded=len(already),
                joined=len(joined),
                created=created,
            )
            # What the change created goes first: undo deletes it, and of a row logged
            # again only the first entry counts, as it was before the upload.
            created_sides = [m for (m,) in _pairs(connection, created)]
            before = _first_of_each(
                {
                    "statement_line": [{"id": line_id} for line_id, _ in new] + already,
                    "statement": [{"id": statement_id}],
                    "movement": [{"id": m} for m in created + created_sides] + joined,
                },
                # What the searches changed in other movements, put back on undo.
                {
                    table: [r for r in rows if r.get("movement_id") not in created]
                    for table, rows in searched.items()
                },
            )
            change_id = _log_change(
                connection, "upload", summary(counted), before, changed_at
            )
            return change_id, counted


def _uploaded_before(
    connection: sqlite3.Connection, row: dict[str, Any]
) -> dict[str, Any] | None:
    """The line already stored that row is, as the index line_already_uploaded tells."""
    stored = connection.execute(
        "SELECT * FROM statement_line WHERE account_id = :account_id "
        "AND card_id IS :card_id AND booking_date = :booking_date "
        "AND value_date IS :value_date AND time IS NULL AND text = :text "
        "AND detail IS NULL AND amount_cents = :amount_cents "
        "AND balance_cents IS :balance_cents AND repeat_no = :repeat_no",
        row,
    ).fetchone()
    return None if stored is None else dict(stored)


def _join(
    connection: sqlite3.Connection, line_id: int, row: dict[str, Any]
) -> sqlite3.Row | None:
    """Join the line with the movement _to_join finds. The movement as it was, or None
    when none qualifies."""
    movement = _to_join(connection, row)
    if movement is not None:
        connection.execute(
            "UPDATE statement_line SET movement_id = ? WHERE id = ?",
            (movement["id"], line_id),
        )
    return movement


def _to_join(connection: sqlite3.Connection, row: dict[str, Any]) -> sqlite3.Row | None:
    """The movement of the line's account and card, same direction and exact amount,
    dated within three days of its day and joined to no other line; the nearest date
    first."""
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
    return movement


def _create(
    connection: sqlite3.Connection,
    line_id: int,
    row: dict[str, Any],
    propose: "Callable[[Store, dict[str, Any]], LineProposed]",
    propose_payment: "Search",
    searched: dict[str, list[dict[str, Any]]],
    changed_at: datetime,
) -> int:
    """The movement a line that joined none brings, classified as a notice's, joined
    to it; the pending payments it may concern searched again into searched."""
    # Here, not above: refund_rules reads the Store this module is part of.
    from aiberfinance.store.refund_rules import (
        _Transaction,
        revisit_claims,
        search_again,
        waiting_payments,
    )

    made = row["movement"]
    # Proposed before the upload when it could tell, so the AI is not asked while
    # every other write waits.
    proposal = row.get("proposal") or propose(_Transaction(connection), row)
    movement_id = insert_movement(
        connection,
        account_id=row["account_id"],
        card_id=made["card_id"],
        day=made["day"],
        time=None,
        amount_cents=row["amount_cents"],
        source="statement",
        merchant=made["merchant"],
        contact=made["contact"],
        memo=made["memo"],
        category=proposal.category,
        refund_of=proposal.refund_of,
        parts=proposal.parts,
        basis=proposal.basis,
        rule_id=proposal.rule_id,
        asset_id=proposal.asset_id,
        ai=proposal.ai,
        ai_parts=proposal.ai_parts,
        other_account_id=proposal.other_account_id,
        # A rule's proposal that is not 'rule' still needs the owner: it waits.
        status="confirmed" if proposal.basis == "rule" else "pending",
        created_at=changed_at,
    )
    connection.execute(
        "UPDATE statement_line SET movement_id = ? WHERE id = ?", (movement_id, line_id)
    )
    if row["amount_cents"] < 0:
        payments = waiting_payments(connection, movement_id)
        search_again(connection, payments, propose_payment, changed_at, searched)
    else:
        revisit_claims(
            connection, [movement_id], changed_at, searched, propose=propose_payment
        )
    return movement_id


def _pairs(connection: sqlite3.Connection, movement_ids: list[int]) -> list[tuple[int]]:
    """The other sides created for those of the movements proposed as transfers."""
    return connection.execute(
        "SELECT pair_id FROM movement WHERE pair_id IS NOT NULL "
        "AND id IN (SELECT value FROM json_each(?))",
        (json.dumps(movement_ids),),
    ).fetchall()


def _first_of_each(*logs: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """The logs as one, each row's first entry only: a pending payment two new expenses
    searched again is logged twice, and only its first entry is as it was."""
    merged: dict[str, dict[int, dict[str, Any]]] = {}
    for log in logs:
        for table, rows in log.items():
            for row in rows:
                merged.setdefault(table, {}).setdefault(row["id"], row)
    return {table: list(rows.values()) for table, rows in merged.items()}
