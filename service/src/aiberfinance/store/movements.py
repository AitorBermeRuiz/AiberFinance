"""Movements with their splits and proposals: writing one, reading them."""

import json
import sqlite3
from collections.abc import Callable
from datetime import date, datetime
from typing import Any, Literal

from aiberfinance.store.base import StoreBase

# What the refunds pointing at expense m pay back, pending ones too. A fragment of SQL.
REFUNDED = """(SELECT ifnull(sum(r.amount_cents), 0)
                 FROM split r WHERE r.refund_of_id = m.id)"""
# What expense m is still owed of its expected refund, never stored: nothing once its
# refunds reach the amount. NULL when it is not marked.
OWED = f"max(m.expected_refund_cents - {REFUNDED}, 0)"
# Exclude the parts that the owner is replacing.
REFUNDED_BESIDES = """(SELECT ifnull(sum(r.amount_cents), 0)
                 FROM split r
                WHERE r.refund_of_id = m.id AND r.movement_id <> :payment)"""
# The owner may displace a proposal, never a confirmed refund.
CONFIRMED_BESIDES = """(SELECT ifnull(sum(r.amount_cents), 0)
                 FROM split r JOIN movement p ON p.id = r.movement_id
                WHERE r.refund_of_id = m.id AND r.movement_id <> :payment
                  AND p.status = 'confirmed')"""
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
                "WHERE name = ? AND kind = ?",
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
        status: str,
        created_at: datetime,
        then: Callable[[sqlite3.Connection, int], object] | None = None,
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
        own. then, given, writes more on the connection with the movement's id, in
        its transaction: kept with it or neither."""
        kind = "expense" if amount_cents < 0 else "income"
        with self._connect() as connection, connection:  # the second commits both rows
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
            created = created_at.strftime("%Y-%m-%d %H:%M")
            if basis is not None:
                author = "ai" if basis in AI_BASES else "code"
                log_proposal(connection, movement_id, author, basis, rule_id, created)
            if ai is not None:
                connection.execute(
                    "INSERT INTO proposal (movement_id, author, basis, amount_cents, "
                    "kind, category_id, created_at) "
                    "SELECT s.movement_id, 'ai', 'ai', s.amount_cents, s.kind, k.id, ? "
                    "FROM split s JOIN category k ON k.name = ? AND k.kind = s.kind "
                    "WHERE s.id = ?",
                    (created, ai, split.lastrowid),
                )
            log_alternative(connection, movement_id, ai_parts, created)
            if then is not None:
                then(connection, movement_id)
            return movement_id

    def pending_movements(self) -> list[dict[str, Any]]:
        """Pending movements, oldest first, each with its splits; not the created side
        of a transfer, which waits with its pair."""
        return self._movements("m.status = 'pending' AND m.source <> 'created'", ())

    def movement(self, movement_id: int) -> dict[str, Any] | None:
        """One movement with its splits, as pending_movements gives them; None when
        there is no such movement."""
        found = self._movements("m.id = ?", (movement_id,))
        return found[0] if found else None

    def confirmed_payment_splits(
        self, contact: str, amount_cents: int
    ) -> list[tuple[str | None, str | None]]:
        """(category, merchant of the expense it refunds) of each split of the latest
        confirmed incoming payment of that amount from contact; empty when none."""
        with self._connect() as connection:
            return connection.execute(
                """
                SELECT k.name, e.merchant
                  FROM split s
                  LEFT JOIN category k ON k.id = s.category_id
                  LEFT JOIN movement e ON e.id = s.refund_of_id
                 WHERE s.movement_id = (
                         SELECT id FROM movement
                          WHERE status = 'confirmed' AND contact = :contact
                            AND amount_cents = :amount
                          ORDER BY date DESC, id DESC LIMIT 1)
                 ORDER BY s.id
                """,
                {"contact": contact, "amount": amount_cents},
            ).fetchall()

    def recent_expenses(self, day: date) -> list[dict[str, Any]]:
        """The expenses dated in the 30 days up to day, the latest first, each with its
        id, date, time, merchant, memo, category, cost_cents, remaining_cents (counting
        pending refunds) and owed_cents (None when it is not marked)."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                f"""
                SELECT m.id, m.date, m.time, m.merchant, m.memo, k.name AS category,
                       -m.amount_cents AS cost_cents,
                       -m.amount_cents - {REFUNDED} AS remaining_cents,
                       {OWED} AS owed_cents
                  FROM movement m
                  JOIN split s ON s.movement_id = m.id AND s.kind = 'expense'
                  JOIN category k ON k.id = s.category_id
                 WHERE m.date BETWEEN date(:day, '-30 days') AND :day
                 ORDER BY m.date DESC, m.time DESC, m.id DESC
                """,
                {"day": day.isoformat()},
            )
            return [dict(row) for row in rows]

    def split_candidates(
        self,
        payment_id: int,
        day: date,
        text: str | None,
        ticked: list[int],
        amount: int,
    ) -> list[dict[str, Any]]:
        """The expenses an incoming payment of this day can be split among, the latest
        first: the ticked ones, and those with something left that, given text, hold it
        in their merchant or memo in any case, of any date, or else are dated in the 30
        days up to the day. Each with its id, date, time, merchant (its memo when it has
        none), remaining_cents and owed_cents, excluding the payment's own
        parts. Keep other reservations when the payment fits without displacing them."""
        reserved = f"""CASE WHEN -m.amount_cents - {REFUNDED_BESIDES} >= :amount
                            THEN {REFUNDED_BESIDES} ELSE {CONFIRMED_BESIDES} END"""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                f"""
                SELECT m.id, m.date, m.time, coalesce(m.merchant, m.memo) AS merchant,
                       -m.amount_cents - {reserved} AS remaining_cents,
                       max(m.expected_refund_cents - {reserved}, 0) AS owed_cents
                  FROM movement m
                  JOIN split s ON s.movement_id = m.id AND s.kind = 'expense'
                 WHERE m.id IN (SELECT value FROM json_each(:ticked))
                    OR (-m.amount_cents - {CONFIRMED_BESIDES} > 0
                        AND CASE WHEN :text IS NULL
                                 THEN m.date BETWEEN date(:day, '-30 days') AND :day
                                 ELSE instr(casefold(m.merchant), casefold(:text)) > 0
                                   OR instr(casefold(m.memo), casefold(:text)) > 0
                             END)
                 ORDER BY m.date DESC, m.time DESC, m.id DESC
                """,
                {
                    "payment": payment_id,
                    "amount": amount,
                    "day": day.isoformat(),
                    "text": text,
                    "ticked": json.dumps(ticked),
                },
            )
            return [dict(row) for row in rows]

    def confirmed_expense_texts(
        self, column: Literal["merchant", "memo"]
    ) -> list[tuple[str, str]]:
        """(text, category) of every confirmed expense with a text in that column, the
        latest first."""
        if column not in ("merchant", "memo"):  # spliced into SQL
            raise ValueError(f"no movement text {column!r}")
        with self._connect() as connection:
            return connection.execute(
                f"""
                SELECT m.{column}, k.name
                  FROM movement m
                  JOIN split s ON s.movement_id = m.id AND s.kind = 'expense'
                  JOIN category k ON k.id = s.category_id
                 WHERE m.status = 'confirmed' AND m.{column} IS NOT NULL
                 -- Within a day, the last entered: not every movement has a time.
                 ORDER BY m.date DESC, m.id DESC
                """
            ).fetchall()

    def _movements(self, where: str, params: tuple[Any, ...]) -> list[dict[str, Any]]:
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                f"""
                SELECT m.id, a.name AS account, c.name AS card, m.date, m.time,
                       m.amount_cents, m.merchant, m.contact, m.memo, m.status, m.note,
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
                                   FROM rule r WHERE r.id = p.rule_id))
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
