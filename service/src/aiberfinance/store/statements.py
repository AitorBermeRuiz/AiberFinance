"""Statements: the templates that read them, and each uploaded file with its lines."""

import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import TYPE_CHECKING, Any, Protocol

from aiberfinance.store.accounts import card_for_line
from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import _log_change
from aiberfinance.store.incoming_rules import Proposed
from aiberfinance.store.movements import insert_movement
from aiberfinance.store.own_transfers import _pair_with_existing, _settle_transfers
from aiberfinance.store.rules import confirm_by_rule

if TYPE_CHECKING:
    from aiberfinance.store import Store
    from aiberfinance.store.refund_rules import Search


class LineProposed(Proposed, Protocol):
    """What the code proposes for a line's new movement, as the domain's Proposal."""

    @property
    def ai(self) -> str | None: ...
    @property
    def pair_with(self) -> int | None: ...


# Whether the line (its merchant and contact) names the movement (a row).
type NamesIt = Callable[[dict[str, Any], dict[str, Any]], bool]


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
        propose: "Callable[[Store, dict[str, Any]], LineProposed]",
        propose_payment: "Search",
        names_it: "NamesIt",
        card: dict[str, int] | None = None,
        dry_run: bool = False,
    ) -> tuple[int, LinesCounted]:
        """Store a statement and those of its lines not uploaded before, join each new
        line with a movement or else create one, source 'statement', as propose
        classifies it, and log it all as one undoable change; its id and the lines
        counted. lines: oldest first, each with what statement_line keeps of it, the
        day it joins around (its real day) and, under 'movement', what a movement
        made from it holds: card_id, day, merchant, contact and memo. As a notice's
        movement does, each new one has the pending payments it may concern searched
        again with propose_payment. A joined movement takes from its line what
        _refresh says; of several to join, names_it tells one whose texts the line
        names. dry_run: all of it is rolled back, to learn what
        propose and propose_payment are asked. card: a credit card file's card_id,
        total, limit and available; its lines are the card's."""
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
            # A day's money out is created before its money in: a line that cancels an
            # expense finds it recorded, whatever the file's order. Reported in file order.
            made = {
                line_id: _create(
                    connection,
                    line_id,
                    row,
                    propose,
                    propose_payment,
                    searched,
                    changed_at,
                )
                for line_id, row in sorted(
                    unjoined,
                    key=lambda t: (t[1]["booking_date"], t[1]["amount_cents"] > 0),
                )
            }
            created = [made[line_id] for line_id, _ in unjoined]
            _settle_transfers(connection, [m["id"] for m in joined] + created, searched)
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


def _join(
    connection: sqlite3.Connection,
    line_id: int,
    row: dict[str, Any],
    names_it: "NamesIt",
) -> sqlite3.Row | None:
    """Join the line with the movement of its account and card, same direction and
    exact amount, dated within three days of its day and joined to no other line: the
    nearest date, then one whose text the line names (names_it), then the first
    recorded. The movement as it was, or None when none qualifies."""
    candidates = connection.execute(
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
        """,
        row,
    ).fetchall()
    if not candidates:
        return None
    nearest = [
        m
        for m in candidates
        if _days_apart(m["date"], row["day"])
        == _days_apart(candidates[0]["date"], row["day"])
    ]
    movement: sqlite3.Row = next(
        (m for m in nearest if names_it(dict(m), row["movement"])), nearest[0]
    )
    connection.execute(
        "UPDATE statement_line SET movement_id = ? WHERE id = ?",
        (movement["id"], line_id),
    )
    return movement


def _join_corrected(
    connection: sqlite3.Connection,
    line_id: int,
    row: dict[str, Any],
    names_it: "NamesIt",
) -> sqlite3.Row | None:
    """Join a card's line that no movement has the amount of (a pre-authorisation, a
    tip) with the one movement of that card, direction and day whose merchant the line
    names, joined to no other line and in one split. The movement as it was, or None
    when there is not exactly one."""
    made = row["movement"]
    if made["card_id"] is None:
        return None
    candidates = connection.execute(
        """
        SELECT m.* FROM movement m
         WHERE m.account_id = :account_id AND m.card_id = :card_id AND m.date = :day
           AND (m.amount_cents < 0) = (:amount_cents < 0)
           AND NOT EXISTS (SELECT 1 FROM statement_line l WHERE l.movement_id = m.id)
        """,
        {**row, "card_id": made["card_id"]},
    ).fetchall()
    named = [m for m in candidates if names_it(dict(m), made)]
    if len(named) != 1:
        return None
    movement: sqlite3.Row = named[0]
    (splits,) = connection.execute(
        "SELECT count(*) FROM split WHERE movement_id = ?", (movement["id"],)
    ).fetchone()
    if splits != 1:  # its parts could not say which one the difference is in
        return None
    connection.execute(
        "UPDATE statement_line SET movement_id = ? WHERE id = ?",
        (movement["id"], line_id),
    )
    return movement


def _days_apart(day: str, other: str) -> int:
    return abs((date.fromisoformat(day) - date.fromisoformat(other)).days)


def _refresh(
    connection: sqlite3.Connection,
    movement: dict[str, Any],
    row: dict[str, Any],
    moment: str,
    before: dict[str, list[dict[str, Any]]],
) -> None:
    """The joined movement as its line tells it: its date worked out again, the line's
    texts where it has none, and, still pending, the owner's expense rule for the
    line's text confirming it. What it changes beyond the movement goes into before."""
    made = row["movement"]
    # A card's notice writes its day and time, which come before the line's day; any
    # other movement's date was its arrival, typed by the owner, or its pair's.
    # shortcut: an Openbank transfer-made notice writes its day too and takes the
    # line's (its value date, the same day as a rule); store where a date came from
    # if they ever differ.
    day = movement["date"] if movement["card_id"] is not None else row["day"]
    if movement["amount_cents"] != row["amount_cents"]:  # joined by _join_corrected
        before["split"] += map(
            dict,
            connection.execute(
                "SELECT * FROM split WHERE movement_id = ?", (movement["id"],)
            ),
        )
        connection.execute(
            "UPDATE split SET amount_cents = ? WHERE movement_id = ?",
            (abs(row["amount_cents"]), movement["id"]),
        )
        connection.execute(
            "UPDATE movement SET amount_cents = ?, notice_amount_cents = ? WHERE id = ?",
            (row["amount_cents"], movement["amount_cents"], movement["id"]),
        )
    connection.execute(
        "UPDATE movement SET date = ?, merchant = coalesce(merchant, ?), "
        "contact = coalesce(contact, ?), memo = coalesce(memo, ?) WHERE id = ?",
        (day, made["merchant"], made["contact"], made["memo"], movement["id"]),
    )
    if movement["status"] == "pending" and movement["amount_cents"] < 0:
        confirm_by_rule(connection, movement["id"], row["text"], moment, before)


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
    proposal = propose(_Transaction(connection), row)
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
        status="confirmed" if proposal.basis in ("rule", "built_in") else "pending",
        created_at=changed_at,
    )
    connection.execute(
        "UPDATE statement_line SET movement_id = ? WHERE id = ?", (movement_id, line_id)
    )
    if proposal.basis == "built_in" and proposal.refund_of is not None:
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
