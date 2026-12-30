"""Statements: the templates that read them, and each uploaded file with its lines."""

import json
import sqlite3
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any, Protocol

from aiberfinance.store.accounts import card_for_line
from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import _log_change
from aiberfinance.store.incoming_rules import Proposed
from aiberfinance.store.line_joining import NamesIt, _join, _join_corrected, _refresh
from aiberfinance.store.movements import insert_movement
from aiberfinance.store.own_transfers import _pair_with_existing, _settle_transfers

if TYPE_CHECKING:
    from aiberfinance.store import Store
    from aiberfinance.store.refund_rules import Search


class LineProposed(Proposed, Protocol):
    """What the code proposes for a line's new movement, as the domain's Proposal."""

    @property
    def ai(self) -> str | None: ...
    @property
    def pair_with(self) -> int | None: ...


class OtherSides(Protocol):
    """The lines that are the other side of a transfer with another bank's movement, by
    their position, as the domain's OtherSides."""

    @property
    def paired(self) -> "Mapping[int, LineProposed]": ...
    @property
    def tied(self) -> set[int]: ...
    @property
    def tied_with(self) -> set[int]: ...


# (the store as the transaction sees it, the lines that joined no movement).
type PairLines = Callable[[Store, list[dict[str, Any]]], OtherSides]


@dataclass(frozen=True)
class LinesCounted:
    read: int
    already_uploaded: int
    joined: int
    created: list[int]  # the movements created from lines that joined none
    corrected: int = 0  # of the joined, those that took the line's amount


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
        pair: PairLines,
        propose: "Callable[[Store, dict[str, Any]], LineProposed]",
        propose_payment: "Search",
        names_it: NamesIt,
        card: dict[str, int] | None = None,
        dry_run: bool = False,
    ) -> tuple[int, LinesCounted]:
        """Store a statement and those of its lines not uploaded before, join each new
        line with a movement or else create one, source 'statement', as propose
        classifies it, and log it all as one undoable change; its id and the lines
        counted. A line that pair finds to be the other side of another bank's movement
        is paired with it instead. lines: oldest first, each with what statement_line
        keeps of it, the day it joins around (its real day) and, under 'movement', what a movement
        made from it holds: card_id, day, merchant, contact and memo. As a notice's
        movement does, each new one has the pending payments it may concern searched
        again with propose_payment. A joined movement takes from its line what
        _refresh says; of several to join, names_it tells one whose texts the line
        names. dry_run: all of it is rolled back, to learn what
        propose and propose_payment are asked. card: a credit card file's card_id,
        total, limit and available; its lines are the card's."""
        # Here, not above: below_zero reads the Store this module is part of.
        from aiberfinance.store.below_zero import keep_above_zero

        moment = changed_at.strftime("%Y-%m-%d %H:%M")
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            figures = card or {}
            statement_id = connection.execute(
                "INSERT INTO statement (account_id, card_id, template_id, file_name, "
                "covers_until, uploaded_at, total_cents, limit_cents, available_cents) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    account_id,
                    figures.get("card_id"),
                    template_id,
                    file_name,
                    covers_until,
                    moment,
                    figures.get("total"),
                    figures.get("limit"),
                    figures.get("available"),
                ),
            ).lastrowid
            new: list[tuple[int, dict[str, Any]]] = []
            # Lines another upload brought: logged so that one is not undone under them.
            already: list[dict[str, Any]] = []
            for position, line in enumerate(lines, start=1):
                kind = line.get("kind", "normal")
                for_card = (
                    card_for_line(connection, account_id, kind)
                    if kind != "normal"
                    else None
                )
                row = line | {
                    "statement_id": statement_id,
                    "account_id": account_id,
                    "card_id": figures.get("card_id"),
                    "position": position,
                    # A settlement or top-up of no card the account has one of is a
                    # line like any other: the owner marks it by hand.
                    "kind": kind if for_card else "normal",
                    "for_card_id": for_card,
                }
                # Not joined yet: a movement taken would make a new line look uploaded.
                cursor = connection.execute(
                    "INSERT INTO statement_line (statement_id, account_id, card_id, "
                    "position, booking_date, value_date, time, text, detail, "
                    "amount_cents, balance_cents, repeat_no, kind, for_card_id) "
                    "VALUES (:statement_id, :account_id, :card_id, :position, "
                    ":booking_date, :value_date, :time, :text, NULL, :amount_cents, "
                    ":balance_cents, :repeat_no, :kind, :for_card_id) "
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
            # The total that a card file's own lines must sum: a repeated line stays in
            # the earlier file, which cannot be undone while this one holds it too.
            connection.execute(
                "UPDATE statement SET total_cents = total_cents - ? WHERE id = ?",
                (sum(line["amount_cents"] for line in already), statement_id),
            )
            joined: list[dict[str, Any]] = []
            refreshed: dict[str, list[dict[str, Any]]] = {"split": [], "proposal": []}
            # A settlement or top-up joins nothing and brings no movement.
            unjoined = [(i, row) for i, row in new if row["kind"] == "normal"]
            corrected = 0
            # All joins first, as a created movement joins none; exact amounts before
            # corrected ones, so a tip never takes the movement another line is.
            for join in (_join, _join_corrected):
                left = []
                for line_id, row in unjoined:
                    movement = join(connection, line_id, row, names_it)
                    if movement is None:
                        left.append((line_id, row))
                    else:
                        joined.append(dict(movement))
                        corrected += join is _join_corrected
                        _refresh(connection, dict(movement), row, moment, refreshed)
                unjoined = left
            searched: dict[str, list[dict[str, Any]]] = {
                "movement": [],
                "split": [],
                "proposal": [],
            }
            created = _create_all(
                connection,
                unjoined,
                pair,
                propose,
                propose_payment,
                searched,
                changed_at,
            )
            _settle_transfers(connection, [m["id"] for m in joined] + created, searched)
            keep_above_zero(connection, changed_at, searched, propose=propose_payment)
            counted = LinesCounted(
                read=len(lines),
                already_uploaded=len(already),
                joined=len(joined),
                created=created,
                corrected=corrected,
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
                refreshed,
                # What the searches changed in other movements, put back on undo.
                {
                    table: [r for r in rows if r.get("movement_id") not in created]
                    for table, rows in searched.items()
                },
            )
            change_id = _log_change(
                connection, "upload", summary(counted), before, changed_at
            )
            if dry_run:
                connection.rollback()
            return change_id, counted


def _uploaded_before(
    connection: sqlite3.Connection, row: dict[str, Any]
) -> dict[str, Any] | None:
    """The line already stored that row is, as the index line_already_uploaded tells."""
    stored = connection.execute(
        "SELECT * FROM statement_line WHERE account_id = :account_id "
        "AND card_id IS :card_id AND booking_date = :booking_date "
        "AND value_date IS :value_date AND time IS :time AND text = :text "
        "AND detail IS NULL AND amount_cents = :amount_cents "
        "AND balance_cents IS :balance_cents AND repeat_no = :repeat_no",
        row,
    ).fetchone()
    return None if stored is None else dict(stored)


def _create_all(
    connection: sqlite3.Connection,
    lines: list[tuple[int, dict[str, Any]]],
    pair: PairLines,
    propose: "Callable[[Store, dict[str, Any]], LineProposed]",
    propose_payment: "Search",
    searched: dict[str, list[dict[str, Any]]],
    changed_at: datetime,
) -> list[int]:
    """The movements the lines that joined none bring, in the lines' order. lines: each
    with its id."""
    from aiberfinance.store.refund_rules import _Transaction  # as in _create

    sides = pair(_Transaction(connection), [row for _, row in lines])
    # A tie is asked about, also when a rule had confirmed the other bank's line.
    for movement in connection.execute(
        "SELECT * FROM movement WHERE status = 'confirmed' "
        "AND id IN (SELECT value FROM json_each(?))",
        (json.dumps(sorted(sides.tied_with)),),
    ).fetchall():
        searched["movement"].append(dict(movement))
        connection.execute(
            "UPDATE movement SET status = 'pending' WHERE id = ?", (movement["id"],)
        )

    # The other sides of transfers first: what they pair with is no expense to pay back.
    # Then a day's money out before its money in: a line that cancels an expense finds it
    # recorded, whatever the file's order.
    def order(position: int) -> tuple[bool, str, bool]:
        row = lines[position][1]
        unpaired = position not in sides.paired
        return unpaired, row["booking_date"], row["amount_cents"] > 0

    made = {
        position: _create(
            connection,
            *lines[position],
            sides.paired.get(position),
            position in sides.tied,
            propose,
            propose_payment,
            searched,
            changed_at,
        )
        for position in sorted(range(len(lines)), key=order)
    }
    return [made[position] for position in range(len(lines))]


def _create(
    connection: sqlite3.Connection,
    line_id: int,
    row: dict[str, Any],
    paired: LineProposed | None,
    tied: bool,
    propose: "Callable[[Store, dict[str, Any]], LineProposed]",
    propose_payment: "Search",
    searched: dict[str, list[dict[str, Any]]],
    changed_at: datetime,
) -> int:
    """The movement a line that joined none brings, classified as a notice's, joined
    to it; the pending payments it may concern searched again into searched. paired: the
    transfer it is a side of, already known. tied: it may be a side of two, so it waits
    for the owner whatever a rule says."""
    # Here, not above: refund_rules reads the Store this module is part of.
    from aiberfinance.store.refund_rules import (
        _Transaction,
        payments_naming,
        revisit_claims,
        search_again,
        waiting_payments,
    )

    made = row["movement"]
    proposal = paired or propose(_Transaction(connection), row)
    settled = proposal.basis in ("rule", "built_in") and not tied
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
        refund_category=proposal.refund_category,
        parts=proposal.parts,
        basis=proposal.basis,
        rule_id=proposal.rule_id,
        asset_id=proposal.asset_id,
        ai=proposal.ai,
        ai_parts=proposal.ai_parts,
        ai_failed=proposal.ai_failed,
        other_account_id=proposal.other_account_id,
        # A rule's proposal that is not 'rule' still needs the owner: it waits.
        status="confirmed" if settled else "pending",
        created_at=changed_at,
    )
    connection.execute(
        "UPDATE statement_line SET movement_id = ? WHERE id = ?", (movement_id, line_id)
    )
    if settled and proposal.basis == "built_in" and proposal.refund_of is not None:
        # The expense it cancels is settled too: no one has to look at either.
        expense = connection.execute(
            "SELECT * FROM movement WHERE id = ?", (proposal.refund_of,)
        ).fetchone()
        searched["movement"].append(dict(expense))
        connection.execute(
            "UPDATE movement SET status = 'confirmed' WHERE id = ?", (expense["id"],)
        )
    if proposal.pair_with is not None:
        _pair_with_existing(connection, movement_id, proposal.pair_with, searched)
        payments = payments_naming(connection, proposal.pair_with)
        search_again(connection, payments, propose_payment, changed_at, searched)
    elif proposal.other_account_id is not None:  # a transfer expects and pays no refund
        pass
    elif row["amount_cents"] < 0:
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
        "SELECT m.pair_id FROM movement m JOIN movement p ON p.id = m.pair_id "
        "WHERE p.source = 'created' AND m.id IN (SELECT value FROM json_each(?))",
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
