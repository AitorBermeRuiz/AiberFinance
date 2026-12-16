"""Where a line naming the owner transfers to: the other bank's line it pairs with, or
the savings account."""

from datetime import date

from aiberfinance.store.base import StoreBase


class OwnTransfersStore(StoreBase):
    def unpaired_line_movement(
        self, account_id: int, amount_cents: int, day: date
    ) -> tuple[int, int] | None:
        """The (movement id, account id) of the movement of another bank account that
        is joined to a line, is of the opposite amount, within three days of day, and is
        no transfer side, card purchase nor expected refund, and nothing pays back or
        is proposed as paying back; the nearest. None when there is none."""
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT m.id, m.account_id FROM movement m
                  JOIN account a ON a.id = m.account_id AND a.kind = 'bank'
                 WHERE m.account_id <> :account AND m.amount_cents = -:amount
                   AND m.pair_id IS NULL AND m.card_id IS NULL
                   AND m.expected_refund_cents IS NULL
                   AND abs(julianday(m.date) - julianday(:day)) <= 3
                   AND EXISTS (SELECT 1 FROM statement_line l WHERE l.movement_id = m.id)
                   AND NOT EXISTS (SELECT 1 FROM split s WHERE s.refund_of_id = m.id)
                   AND NOT EXISTS (SELECT 1 FROM proposal p WHERE p.refund_of_id = m.id)
                 ORDER BY abs(julianday(m.date) - julianday(:day)), m.id LIMIT 1
                """,
                {"account": account_id, "amount": amount_cents, "day": day.isoformat()},
            ).fetchone()
            return (row[0], row[1]) if row else None

    def savings_account(self) -> int | None:
        """The one Inversiones account; None when none or several are."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id FROM account WHERE kind = 'investments' LIMIT 2"
            ).fetchall()
            return int(rows[0][0]) if len(rows) == 1 else None
