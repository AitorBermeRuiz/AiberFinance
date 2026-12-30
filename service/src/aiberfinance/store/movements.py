"""Movements with their splits and proposals: writing one, reading them."""

import sqlite3
from collections.abc import Callable
from datetime import date, datetime

from aiberfinance.store.base import StoreBase

# What the refunds pointing at expense m pay back, pending ones too. A fragment of SQL.
REFUNDED = """(SELECT ifnull(sum(r.amount_cents), 0)
                 FROM split r WHERE r.refund_of_id = m.id)"""
# What expense m is still owed of its expected refund, never stored: nothing once its
# refunds reach the amount. NULL when it is not marked.
OWED = f"max(m.expected_refund_cents - {REFUNDED}, 0)"
# What split s of movement m adds to what its category spent: an expense, its cost once its
# refunds are taken off; a refund of the category, less than nothing. A refund linked to an
# expense has no category, so joining s with its category leaves it out.
COST = f"""(CASE s.kind WHEN 'refund' THEN -s.amount_cents
                 ELSE s.amount_cents - {REFUNDED} END)"""
# The bases of a proposal the AI made.
AI_BASES = ("ai", "ai_split", "memo_amounts")


def write_splits(
    connection: sqlite3.Connection,
    movement_id: int,
    kind: str,
    category: str | None,
    refund_of: int | None,
    refund_category: str | None,
    parts: list[tuple[int | None, int]] | None,
    amount_cents: int,
    asset_id: int | None,
) -> sqlite3.Cursor:
    """Write a movement's splits as add_movement describes them; the last one's
    cursor. Raises LookupError, rolling the transaction back, for no such category."""
    for expense, cents in parts or [(refund_of, abs(amount_cents))]:
        if refund_category is not None:
            split = connection.execute(
                "INSERT INTO split (movement_id, amount_cents, kind, category_id) "
                "SELECT ?, ?, 'refund', id FROM category WHERE name = ? "
                "AND kind = 'expense' AND retired_from_month IS NULL",
                (movement_id, cents, refund_category),
            )
        elif expense is not None:
            split = connection.execute(
                "INSERT INTO split (movement_id, amount_cents, kind, "
                "refund_of_id) VALUES (?, ?, 'refund', ?)",
                (movement_id, cents, expense),
            )
        else:
            split = connection.execute(
                "INSERT INTO split (movement_id, amount_cents, kind, "
                "category_id, asset_id) SELECT ?, ?, ?, id, ? FROM category "
                "WHERE name = ? AND kind = ? AND retired_from_month IS NULL",
                (movement_id, cents, kind, asset_id, category, kind),
            )
        if split.rowcount != 1:  # raising rolls the movement back too
            raise LookupError(
                f"the store has no {kind} category {refund_category or category!r}"
            )
    return split


def log_proposal(
    connection: sqlite3.Connection,
    movement_id: int,
    author: str,
    basis: str,
    rule_id: int | None,
    created: str,
) -> list[int]:
    """Log a movement's splits as one proposal each; their ids."""
    cursor = connection.execute(
        "INSERT INTO proposal (movement_id, author, basis, rule_id, "
        "amount_cents, kind, category_id, refund_of_id, asset_id, "
        "created_at) SELECT movement_id, ?, ?, ?, amount_cents, kind, "
        "category_id, refund_of_id, asset_id, ? FROM split "
        "WHERE movement_id = ? "
        "ORDER BY id",
        (author, basis, rule_id, created, movement_id),
    )
    return [
        id_
        for (id_,) in connection.execute(
            "SELECT id FROM proposal WHERE movement_id = ? ORDER BY id DESC LIMIT ?",
            (movement_id, cursor.rowcount),
        )
    ]


def log_alternative(
    connection: sqlite3.Connection,
    movement_id: int,
    ai_parts: list[tuple[int | None, int]] | None,
    ai_failed: bool,
    created: str,
) -> list[int]:
    """Log the AI's alternative parts beside the code's, or that it was asked and did not
    answer: a row of the whole payment that proposes nothing. Their ids for undo."""
    ids = []
    if ai_failed:
        cursor = connection.execute(
            "INSERT INTO proposal (movement_id, author, basis, amount_cents, kind, "
            "created_at) SELECT id, 'ai', 'ai_unavailable', amount_cents, 'income', ? "
            "FROM movement WHERE id = ?",
            (created, movement_id),
        )
        assert cursor.lastrowid is not None
        ids.append(cursor.lastrowid)
    for expense, cents in ai_parts or []:
        cursor = connection.execute(
            "INSERT INTO proposal (movement_id, author, basis, amount_cents, "
            "kind, category_id, refund_of_id, created_at) "
            "VALUES (?, 'ai', 'ai', ?, ?, (SELECT id FROM category "
            "WHERE name = 'Otros ingresos' AND kind = 'income' AND ? IS NULL), "
            "?, ?)",
            (
                movement_id,
                cents,
                "income" if expense is None else "refund",
                expense,
                expense,
                created,
            ),
        )
        assert cursor.lastrowid is not None
        ids.append(cursor.lastrowid)
    return ids


def create_other_side(
    connection: sqlite3.Connection, movement_id: int, account_id: int, created: str
) -> int:
    """Make a movement a transfer side by creating its other side in that account
    (ADR 0003), with the opposite amount, its date and status; the created side's id.
    A transfer is no expense: nothing is expected back from it."""
    cursor = connection.execute(
        "INSERT INTO movement (account_id, date, amount_cents, source, status, "
        "pair_id, created_at) SELECT ?, date, -amount_cents, 'created', status, id, ? "
        "FROM movement WHERE id = ?",
        (account_id, created, movement_id),
    )
    assert cursor.lastrowid is not None
    connection.execute(
        "UPDATE movement SET pair_id = ?, expected_refund_cents = NULL WHERE id = ?",
        (cursor.lastrowid, movement_id),
    )
    return cursor.lastrowid


def propose_transfer(
    connection: sqlite3.Connection,
    movement_id: int,
    account_id: int,
    basis: str,
    amount_cents: int,
    created: str,
) -> tuple[int, int]:
    """Make a movement with no splits a proposed transfer with that account: its other
    side created and the proposal logged with its basis; (the created side's id, the
    proposal's id)."""
    side = create_other_side(connection, movement_id, account_id, created)
    cursor = connection.execute(
        "INSERT INTO proposal (movement_id, author, basis, amount_cents, "
        "kind, account_id, created_at) "
        "VALUES (?, 'code', ?, ?, 'transfer', ?, ?)",
        (movement_id, basis, abs(amount_cents), account_id, created),
    )
    assert cursor.lastrowid is not None
    return side, cursor.lastrowid


def insert_movement(
    connection: sqlite3.Connection,
    *,
    account_id: int,
    card_id: int | None,
    day: date,
    time: str | None,
    amount_cents: int,
    source: str,
    merchant: str | None = None,
    contact: str | None = None,
    memo: str | None = None,
    category: str | None,
    refund_of: int | None = None,
    refund_category: str | None = None,
    parts: list[tuple[int | None, int]] | None = None,
    basis: str | None,
    rule_id: int | None = None,
    asset_id: int | None = None,
    ai: str | None = None,
    ai_parts: list[tuple[int | None, int]] | None = None,
    ai_failed: bool = False,
    other_account_id: int | None = None,
    status: str,
    created_at: datetime,
) -> int:
    """Store a movement with its one split: an expense in an expense category when
    money goes out (amount_cents < 0), an income in an income category when it
    comes in, or, given refund_of or refund_category instead, the refund of that
    expense or expense category. parts, for money in, are its splits instead: (expense id, cents)
    each, or (None, cents) of income in category. basis says why the code
    proposed it, and the splits are logged as its proposal, with the rule that
    classified it if any; None for history entered without one. asset_id is the
    asset of its income, rent. The proposal is
    the AI's when basis is one of AI_BASES; ai is the AI's expense category beside
    the code's proposal, and ai_parts the AI's parts of money in beside it, as
    parts are, (None, cents) in Otros ingresos: each logged as proposals of their
    own. ai_failed: the AI was asked about money in and did not answer, logged too. other_account_id, given, makes it a proposed transfer with that account
    instead: no splits, and its other side created."""
    kind = "expense" if amount_cents < 0 else "income"
    cursor = connection.execute(
        "INSERT INTO movement (account_id, date, time, amount_cents, card_id, "
        "source, merchant, contact, memo, status, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            account_id,
            day.isoformat(),
            time,
            amount_cents,
            card_id,
            source,
            merchant,
            contact,
            memo,
            status,
            created_at.strftime("%Y-%m-%d %H:%M"),
        ),
    )
    movement_id = cursor.lastrowid
    assert movement_id is not None
    created = created_at.strftime("%Y-%m-%d %H:%M")
    if other_account_id is not None:
        assert basis is not None  # a proposed transfer always says why
        propose_transfer(
            connection,
            movement_id,
            other_account_id,
            basis,
            amount_cents,
            created,
        )
    else:
        split = write_splits(
            connection,
            movement_id,
            kind,
            category,
            refund_of,
            refund_category,
            parts,
            amount_cents,
            asset_id,
        )
    if basis is not None and other_account_id is None:
        author = "ai" if basis in AI_BASES else "code"
        log_proposal(connection, movement_id, author, basis, rule_id, created)
    if ai is not None:
        connection.execute(
            "INSERT INTO proposal (movement_id, author, basis, amount_cents, "
            "kind, category_id, created_at) "
            "SELECT s.movement_id, 'ai', 'ai', s.amount_cents, s.kind, k.id, ? "
            "FROM split s JOIN category k ON k.name = ? AND k.kind = s.kind "
            "AND k.retired_from_month IS NULL "
            "WHERE s.id = ?",
            (created, ai, split.lastrowid),
        )
    log_alternative(connection, movement_id, ai_parts, ai_failed, created)
    return movement_id


class MovementsStore(StoreBase):
    def add_movement(
        self,
        *,
        account_id: int,
        card_id: int | None,
        day: date,
        time: str | None,
        amount_cents: int,
        source: str,
        merchant: str | None = None,
        contact: str | None = None,
        memo: str | None = None,
        category: str | None,
        refund_of: int | None = None,
        refund_category: str | None = None,
        parts: list[tuple[int | None, int]] | None = None,
        basis: str | None,
        rule_id: int | None = None,
        asset_id: int | None = None,
        ai: str | None = None,
        ai_parts: list[tuple[int | None, int]] | None = None,
        ai_failed: bool = False,
        other_account_id: int | None = None,
        status: str,
        created_at: datetime,
        then: Callable[[sqlite3.Connection, int], object] | None = None,
    ) -> int:
        """Store a movement as insert_movement does, in a transaction of its own. then,
        given, writes more on the connection with the movement's id, in its
        transaction: kept with it or neither."""
        with self._connect() as connection, connection:  # the second commits all
            movement_id = insert_movement(
                connection,
                account_id=account_id,
                card_id=card_id,
                day=day,
                time=time,
                amount_cents=amount_cents,
                source=source,
                merchant=merchant,
                contact=contact,
                memo=memo,
                category=category,
                refund_of=refund_of,
                refund_category=refund_category,
                parts=parts,
                basis=basis,
                rule_id=rule_id,
                asset_id=asset_id,
                ai=ai,
                ai_parts=ai_parts,
                ai_failed=ai_failed,
                other_account_id=other_account_id,
                status=status,
                created_at=created_at,
            )
            if then is not None:
                then(connection, movement_id)
            return movement_id
