"""Movements with their splits and proposals: writing one, reading them."""

import json
import sqlite3
from collections.abc import Callable
from datetime import date, datetime
from typing import Any

from aiberfinance.store.base import StoreBase
from aiberfinance.store.recurring import IS_RECURRING

# What the refunds pointing at expense m pay back, pending ones too. A fragment of SQL.
REFUNDED = """(SELECT ifnull(sum(r.amount_cents), 0)
                 FROM split r WHERE r.refund_of_id = m.id)"""
# What expense m is still owed of its expected refund, never stored: nothing once its
# refunds reach the amount. NULL when it is not marked.
OWED = f"max(m.expected_refund_cents - {REFUNDED}, 0)"
# The bases of a proposal the AI made.
AI_BASES = ("ai", "ai_split", "memo_amounts")


def write_splits(
    connection: sqlite3.Connection,
    movement_id: int,
    kind: str,
    category: str | None,
    refund_of: int | None,
    parts: list[tuple[int | None, int]] | None,
    amount_cents: int,
    asset_id: int | None,
) -> sqlite3.Cursor:
    """Write a movement's splits as add_movement describes them; the last one's
    cursor. Raises LookupError, rolling the transaction back, for no such category."""
    for expense, cents in parts or [(refund_of, abs(amount_cents))]:
        if expense is not None:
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
            raise LookupError(f"the store has no {kind} category {category!r}")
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
    created: str,
) -> list[int]:
    """Log the AI's alternative parts beside the code's; their ids for undo."""
    ids = []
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
    parts: list[tuple[int | None, int]] | None = None,
    basis: str | None,
    rule_id: int | None = None,
    asset_id: int | None = None,
    ai: str | None = None,
    ai_parts: list[tuple[int | None, int]] | None = None,
    other_account_id: int | None = None,
    status: str,
    created_at: datetime,
) -> int:
    """Store a movement with its one split: an expense in an expense category when
    money goes out (amount_cents < 0), an income in an income category when it
    comes in, or, given refund_of instead of a category, the refund of that
    expense. parts, for money in, are its splits instead: (expense id, cents)
    each, or (None, cents) of income in category. basis says why the code
    proposed it, and the splits are logged as its proposal, with the rule that
    classified it if any; None for history entered without one. asset_id is the
    asset of its income, rent. The proposal is
    the AI's when basis is one of AI_BASES; ai is the AI's expense category beside
    the code's proposal, and ai_parts the AI's parts of money in beside it, as
    parts are, (None, cents) in Otros ingresos: each logged as proposals of their
    own. other_account_id, given, makes it a proposed transfer with that account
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
    log_alternative(connection, movement_id, ai_parts, created)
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
        parts: list[tuple[int | None, int]] | None = None,
        basis: str | None,
        rule_id: int | None = None,
        asset_id: int | None = None,
        ai: str | None = None,
        ai_parts: list[tuple[int | None, int]] | None = None,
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
                parts=parts,
                basis=basis,
                rule_id=rule_id,
                asset_id=asset_id,
                ai=ai,
                ai_parts=ai_parts,
                other_account_id=other_account_id,
                status=status,
                created_at=created_at,
            )
            if then is not None:
                then(connection, movement_id)
            return movement_id

    def pending_movements(self) -> list[dict[str, Any]]:
        """Pending movements, oldest first, each with its splits; a transfer once, by
        the side that came first: the created side waits with its pair, and keeps
        waiting so once its real side has joined it."""
        return self._movements(
            "m.status = 'pending' AND (m.pair_id IS NULL OR m.id < m.pair_id)", ()
        )

    def movement(self, movement_id: int) -> dict[str, Any] | None:
        """One movement with its splits, as pending_movements gives them; None when
        there is no such movement."""
        found = self._movements("m.id = ?", (movement_id,))
        return found[0] if found else None

    def _movements(self, where: str, params: tuple[Any, ...]) -> list[dict[str, Any]]:
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                f"""
                SELECT m.id, a.name AS account, c.name AS card, m.date, m.time,
                       m.amount_cents, m.notice_amount_cents, m.merchant, m.contact,
                       m.memo, m.status, m.note,
                       (SELECT json_group_array(json_object(
                                 'amount_cents', s.amount_cents, 'kind', s.kind,
                                 'category', k.name, 'refund_of', s.refund_of_id))
                          FROM split s LEFT JOIN category k ON k.id = s.category_id
                         WHERE s.movement_id = m.id) AS splits,
                       (SELECT json_object(
                                 'basis', p.basis, 'category', k.name,
                                 -- the AI's category when it is not the code's
                                 'alternative', CASE WHEN p.author = 'code'
                                                      AND m.amount_cents < 0 THEN
                                   (SELECT nullif(ka.name, k.name)
                                      FROM proposal a
                                      JOIN category ka ON ka.id = a.category_id
                                     WHERE a.movement_id = m.id
                                       AND a.author = 'ai'
                                     ORDER BY a.id DESC LIMIT 1) END,
                                 -- the AI's parts of money in, logged only when
                                 -- they are not the code's
                                 'ai_parts', CASE WHEN p.author = 'code'
                                                   AND m.amount_cents > 0
                                                   -- none once an expense of it
                                                   -- is deleted: the rest would
                                                   -- not sum the payment
                                                   AND NOT EXISTS (
                                     SELECT 1 FROM proposal d
                                      WHERE d.movement_id = m.id
                                        AND d.author = 'ai'
                                        AND d.kind = 'refund'
                                        AND d.refund_of_id IS NULL) THEN
                                   (SELECT json_group_array(json_object(
                                             'amount_cents', a.amount_cents,
                                             'refund_of', a.refund_of_id,
                                             'category', ka.name))
                                      FROM proposal a
                                      LEFT JOIN category ka ON ka.id = a.category_id
                                     WHERE a.movement_id = m.id
                                       AND a.author = 'ai') END,
                                 -- a refund's expense, as its reason names it
                                 'refund_of', (SELECT json_object(
                                     'who', coalesce(e.merchant, e.contact, e.memo),
                                     'date', e.date)
                                   FROM movement e WHERE e.id = p.refund_of_id),
                                 -- a waiting refund rule's merchant, as its
                                 -- reason names it
                                 'refund_merchant', (SELECT r.refund_merchant
                                   FROM rule r WHERE r.id = p.rule_id),
                                 -- a proposed transfer's other account
                                 'other_account', (SELECT o.name FROM account o
                                                    WHERE o.id = p.account_id))
                          FROM proposal p LEFT JOIN category k ON k.id = p.category_id
                         -- the code's latest, else the AI's
                         WHERE p.movement_id = m.id
                         ORDER BY p.author = 'code' DESC, p.id DESC
                         LIMIT 1) AS proposal,
                       CASE WHEN EXISTS (SELECT 1 FROM split x
                                          WHERE x.movement_id = m.id
                                            AND x.kind = 'expense')
                            THEN {REFUNDED} END AS refunded_cents,
                       m.expected_refund_cents, {OWED} AS owed_cents,
                       EXISTS (SELECT 1 FROM statement_line l
                                WHERE l.movement_id = m.id) AS reconciled,
                       {IS_RECURRING} AS recurring,
                       (SELECT json_object(
                                 'pair_id', o.id, 'other_account', oa.name,
                                 'direction', CASE WHEN m.amount_cents < 0
                                                   THEN 'out' ELSE 'in' END,
                                 'side', CASE WHEN m.source = 'created'
                                              THEN 'created' ELSE 'captured' END)
                          FROM movement o JOIN account oa ON oa.id = o.account_id
                         WHERE o.id = m.pair_id) AS transfer
                  FROM movement m
                  JOIN account a ON a.id = m.account_id
                  LEFT JOIN card c ON c.id = m.card_id
                 WHERE {where}
                 ORDER BY m.date, m.time, m.id
                """,  # where is always a literal from this class, never input
                params,
            )
            return [
                dict(row)
                | {
                    "splits": json.loads(row["splits"]),
                    "proposal": row["proposal"] and json.loads(row["proposal"]),
                    "transfer": row["transfer"] and json.loads(row["transfer"]),
                }
                for row in rows
            ]
