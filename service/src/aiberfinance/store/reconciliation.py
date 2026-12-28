"""What a month's reconciliation reads from the store: the statements and their lines
against the movements, per bank account."""

import sqlite3
from typing import Any

from aiberfinance.store.base import StoreBase


class ReconciliationStore(StoreBase):
    def bank_accounts(self) -> list[dict[str, Any]]:
        """The bank accounts, oldest first, each with when it started and the day its
        latest upload covers up to (None when nothing was uploaded)."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT a.id, a.name, a.start_date, (SELECT max(covers_until) "
                "FROM statement s WHERE s.account_id = a.id AND s.card_id IS NULL) "
                "AS uploaded_until FROM account a WHERE a.kind = 'bank' ORDER BY a.id"
            )
            return [dict(row) for row in rows]

    def missing_stretches(self, account_id: int) -> list[dict[str, str]]:
        """Where the balances of the account's lines do not chain: each line whose
        balance minus its amount is not the balance of the line before, as that
        line's day and its own. The lines of every upload are taken as one list, by
        operation day, and each file's order within a day."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT after, before FROM (
                  SELECT lag(booking_date) OVER chain AS after,
                         booking_date AS before,
                         balance_cents - amount_cents AS expected,
                         lag(balance_cents) OVER chain AS previous
                    FROM statement_line
                   WHERE account_id = ? AND card_id IS NULL
                     AND balance_cents IS NOT NULL
                  WINDOW chain AS (ORDER BY booking_date, statement_id, position)
                ) WHERE previous IS NOT expected AND after IS NOT NULL
                """,
                (account_id,),
            )
            return [dict(row) for row in rows]

    def lines_without_movement(
        self, account_id: int, month: str, card_id: int | None = None
    ) -> list[dict[str, Any]]:
        """The account's lines (or the credit card's, with card_id) operated in the
        month ('YYYY-MM') that are joined to no movement, bar settlements and top-ups,
        which have none."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT id, booking_date AS date, text, amount_cents FROM statement_line "
                "WHERE account_id = ? AND card_id IS ? AND kind = 'normal' "
                "AND movement_id IS NULL AND substr(booking_date, 1, 7) = ? "
                "ORDER BY booking_date, statement_id, position",
                (account_id, card_id, month),
            )
            return [dict(row) for row in rows]

    def corrected_amounts(self, account_id: int, month: str) -> list[dict[str, Any]]:
        """The account's movements dated in the month ('YYYY-MM') whose statement line
        corrected their amount."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT id, date, coalesce(merchant, contact, memo, '') AS text, "
                "amount_cents, notice_amount_cents FROM movement "
                "WHERE account_id = ? AND substr(date, 1, 7) = ? "
                "AND notice_amount_cents IS NOT NULL ORDER BY date, id",
                (account_id, month),
            )
            return [dict(row) for row in rows]

    def lines_to_join(self, movement_id: int) -> list[dict[str, Any]]:
        """The statement lines the movement could be joined with by hand: its account's,
        its direction, booked within a week of its date, and joined to no movement but
        the one they brought. Nearest first."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT l.id, l.booking_date AS date, l.text, l.amount_cents,
                       l.movement_id
                  FROM statement_line l JOIN movement m ON m.id = :id
                 WHERE l.account_id = m.account_id AND l.card_id IS NULL
                   AND l.kind = 'normal'
                   AND (l.amount_cents < 0) = (m.amount_cents < 0)
                   AND abs(julianday(l.booking_date) - julianday(m.date)) <= 7
                   AND (l.movement_id IS NULL
                        OR (SELECT source FROM movement b WHERE b.id = l.movement_id)
                           = 'statement')
                 ORDER BY abs(julianday(l.booking_date) - julianday(m.date)), l.id
                """,
                {"id": movement_id},
            )
            return [dict(row) for row in rows]

    def movements_without_line(
        self, account_id: int, start_date: str, until: str
    ) -> list[dict[str, Any]]:
        """The account's movements dated from start_date up to the day before until
        that no line is joined to. A virtual card's purchases expect none, and a
        credit card's are in the card's own file."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT m.id, m.date, coalesce(m.merchant, m.contact, m.memo, '') AS text,
                       m.amount_cents
                  FROM movement m
                 WHERE m.account_id = ? AND m.date >= ? AND m.date < ?
                   AND (m.card_id IS NULL
                        OR (SELECT kind FROM card WHERE id = m.card_id) = 'debit')
                   AND NOT EXISTS (SELECT 1 FROM statement_line l
                                    WHERE l.movement_id = m.id)
                 ORDER BY m.date, m.id
                """,
                (account_id, start_date, until),
            )
            return [dict(row) for row in rows]

    def cards(self) -> list[dict[str, Any]]:
        """The credit and virtual cards, oldest first, each with its account and what
        it started with; a credit card with the day its latest file covers up to."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT c.id, c.account_id, c.kind, c.name, c.start_date, "
                "c.opening_cents, (SELECT max(covers_until) FROM statement s "
                "WHERE s.card_id = c.id) AS uploaded_until FROM card c "
                "WHERE c.kind IN ('credit', 'virtual') ORDER BY c.id"
            )
            return [dict(row) for row in rows]

    def card_flows(self, card_id: int) -> dict[str, int]:
        """What the card's purchases (spent, a refund lowers it), settlements (settled),
        top-ups (loaded) and money taken back from it (returned) since its start date
        add up to, all as positive amounts. Its opening figure holds what came before."""
        with self._connect() as connection:
            spent, settled, loaded, returned = connection.execute(
                """
                SELECT
                  -coalesce((SELECT sum(m.amount_cents) FROM movement m
                              JOIN card c ON c.id = m.card_id
                             WHERE m.card_id = :card AND m.date >= c.start_date), 0),
                  -coalesce((SELECT sum(l.amount_cents) FROM statement_line l
                              JOIN card c ON c.id = l.for_card_id
                             WHERE l.for_card_id = :card AND l.kind = 'settlement'
                               AND l.booking_date >= c.start_date), 0),
                  -coalesce((SELECT sum(l.amount_cents) FROM statement_line l
                              JOIN card c ON c.id = l.for_card_id
                             WHERE l.for_card_id = :card AND l.kind = 'topup'
                               AND l.amount_cents < 0
                               AND l.booking_date >= c.start_date), 0),
                  coalesce((SELECT sum(l.amount_cents) FROM statement_line l
                              JOIN card c ON c.id = l.for_card_id
                             WHERE l.for_card_id = :card AND l.kind = 'topup'
                               AND l.amount_cents > 0
                               AND l.booking_date >= c.start_date), 0)
                """,
                {"card": card_id},
            ).fetchone()
            return {
                "spent": spent,
                "settled": settled,
                "loaded": loaded,
                "returned": returned,
            }

    def card_statement_sums(self, card_id: int, month: str) -> tuple[int, int] | None:
        """What the lines of the card's newest file with a line operated in the month
        add up to, and what they should: its total less the lines an earlier file
        brought. None when no file has one: a file uploaded again holds no line of
        its own."""
        with self._connect() as connection:
            return connection.execute(  # type: ignore[no-any-return]
                """
                SELECT (SELECT sum(amount_cents) FROM statement_line
                         WHERE statement_id = s.id), s.total_cents
                  FROM statement s
                 WHERE s.card_id = ? AND EXISTS (
                         SELECT 1 FROM statement_line l WHERE l.statement_id = s.id
                            AND substr(l.booking_date, 1, 7) = ?)
                 ORDER BY s.id DESC LIMIT 1
                """,
                (card_id, month),
            ).fetchone()

    def card_figures_of_the_bank(self, card_id: int) -> tuple[int, int] | None:
        """The limit and the available of the card's newest file; None without one."""
        with self._connect() as connection:
            return connection.execute(  # type: ignore[no-any-return]
                "SELECT limit_cents, available_cents FROM statement "
                "WHERE card_id = ? AND limit_cents IS NOT NULL ORDER BY id DESC LIMIT 1",
                (card_id,),
            ).fetchone()

    def card_movements_without_line(
        self, card_id: int, start_date: str, until: str
    ) -> list[dict[str, Any]]:
        """The card's movements dated from start_date up to the day before until that
        no line is joined to."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT m.id, m.date, coalesce(m.merchant, m.contact, m.memo, '') AS text,
                       m.amount_cents
                  FROM movement m
                 WHERE m.card_id = ? AND m.date >= ? AND m.date < ?
                   AND NOT EXISTS (SELECT 1 FROM statement_line l
                                    WHERE l.movement_id = m.id)
                 ORDER BY m.date, m.id
                """,
                (card_id, start_date, until),
            )
            return [dict(row) for row in rows]

    def balances(self, account_id: int) -> dict[str, int | None]:
        """The bank's balance (the newest line's, None when no line has one) and the
        system's: the opening balance plus the movements since the start date."""
        with self._connect() as connection:
            bank = connection.execute(
                "SELECT balance_cents FROM statement_line WHERE account_id = ? "
                "AND card_id IS NULL AND balance_cents IS NOT NULL "
                "ORDER BY booking_date DESC, statement_id DESC, position DESC LIMIT 1",
                (account_id,),
            ).fetchone()
            (system,) = connection.execute(
                "SELECT a.opening_balance_cents + coalesce((SELECT sum(amount_cents) "
                "FROM movement m WHERE m.account_id = a.id AND m.date >= a.start_date), 0) "
                "FROM account a WHERE a.id = ?",
                (account_id,),
            ).fetchone()
            return {"bank": bank[0] if bank else None, "system": system}
