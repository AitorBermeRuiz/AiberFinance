"""Reading movements: the pending ones, the ones that meet filters, one by id, with
their splits and proposals."""

import json
import sqlite3
from typing import Any

from aiberfinance.store.base import StoreBase
from aiberfinance.store.movements import OWED, REFUNDED
from aiberfinance.store.recurring import IS_RECURRING

# The owner's name for movement m, from the most specific rule that matches it: an
# expense rule by its merchant, an income rule by its contact. A Sheets total has no text
# of its own, so it is named as what it is. A fragment of SQL.
DISPLAY_NAME = """iif(m.source = 'sheets', 'Total de Sheets', (SELECT r.display_name FROM rule r
                    WHERE (m.amount_cents < 0 AND r.kind = 'expense'
                           AND instr(casefold(m.merchant), casefold(r.match_text)) > 0
                           AND (r.amount_cents IS NULL
                                OR r.amount_cents = -m.amount_cents))
                       OR (m.amount_cents > 0 AND r.kind = 'income'
                           AND casefold(m.contact) = casefold(r.match_text)
                           AND (r.amount_cents IS NULL
                                OR r.amount_cents = m.amount_cents))
                    ORDER BY r.amount_cents IS NOT NULL DESC,
                             length(r.match_text) DESC, r.id
                    LIMIT 1))"""


class MovementReadingStore(StoreBase):
    def pending_movements(self) -> list[dict[str, Any]]:
        """Pending movements, oldest first, each with its splits; a transfer once, by
        the side that came first: the created side waits with its pair, and keeps
        waiting so once its real side has joined it."""
        return self._movements(
            "m.status = 'pending' AND (m.pair_id IS NULL OR m.id < m.pair_id)", ()
        )

    def find_movements(
        self,
        *,
        month: str | None,
        account: str | None,
        category: str | None,
        status: str | None,
        text: str | None,
    ) -> list[dict[str, Any]]:
        """The movements that meet every filter given, newest first. A transfer is one
        entry, unless an account is asked for: then its side in that account."""
        where, params = ["1"], []
        for condition, value in (
            ("substr(m.date, 1, 7) = ?", month),
            ("a.name = ?", account),
            (
                "EXISTS (SELECT 1 FROM split s JOIN category k ON k.id = s.category_id "
                "WHERE s.movement_id = m.id AND k.name = ?)",
                category,
            ),
            ("m.status = ?", status),
            (
                "instr(casefold(ifnull(m.merchant, '') || char(10) || "
                "ifnull(m.contact, '') || char(10) || ifnull(m.memo, '') || char(10) "
                f"|| ifnull({DISPLAY_NAME}, '')), casefold(?)) > 0",
                text,
            ),
        ):
            if value is not None:
                where.append(condition)
                params.append(value)
        if account is None:
            where.append("(m.pair_id IS NULL OR m.id < m.pair_id)")
        return self._movements(" AND ".join(where), tuple(params))[::-1]

    def statement_line_of(self, movement_id: int) -> dict[str, Any] | None:
        """The line joined to a movement: its text and both bank dates."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            line = connection.execute(
                "SELECT text, booking_date, value_date FROM statement_line "
                "WHERE movement_id = ?",
                (movement_id,),
            ).fetchone()
        return dict(line) if line else None

    def refunds_of(self, movement_id: int) -> list[dict[str, Any]]:
        """The payments that pay back an expense, pending ones too, oldest first."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            return [
                dict(row)
                for row in connection.execute(
                    "SELECT p.id AS movement_id, p.date, r.amount_cents, "
                    "coalesce(p.contact, p.memo) AS who "
                    "FROM split r JOIN movement p ON p.id = r.movement_id "
                    "WHERE r.refund_of_id = ? ORDER BY p.date, p.time, p.id",
                    (movement_id,),
                )
            ]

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
                                 'category', k.name, 'refund_of', s.refund_of_id,
                                 'asset', a.name))
                          FROM split s LEFT JOIN category k ON k.id = s.category_id
                          LEFT JOIN asset a ON a.id = s.asset_id
                         WHERE s.movement_id = m.id) AS splits,
                       (SELECT json_object(
                                 'basis', p.basis, 'kind', p.kind, 'category', k.name,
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
                                       AND a.author = 'ai'
                                       AND a.basis <> 'ai_unavailable') END,
                                 -- the AI did not answer about the money in;
                                 -- of a proposal a later one replaced, nothing
                                 'ai_failed', EXISTS (
                                   SELECT 1 FROM proposal a
                                    WHERE a.movement_id = m.id AND a.id > p.id
                                      AND a.author = 'ai'
                                      AND a.basis = 'ai_unavailable'),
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
                       {DISPLAY_NAME} AS display_name,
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
