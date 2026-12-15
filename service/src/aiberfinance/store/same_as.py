"""Is it the one you entered? A notice and a hand entry that could be the same."""

import sqlite3
from datetime import datetime

from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import _log_change, _rows_of

THEY_ARE_TWO = "they_are_two"


class SameAsStore(StoreBase):
    def same_as_questions(self) -> list[tuple[int, int]]:
        """Each captured notice and hand entry that could be the same, as (notice id,
        entered id)."""
        with self._connect() as connection:
            return _questions(connection)

    def join_entered(
        self, notice_id: int, entered_id: int, *, summary: str, changed_at: datetime
    ) -> int | None:
        """Join a notice with the hand entry it is, as a notice joins the created side
        of a transfer: the entry keeps its id, splits, status and note, and takes the
        notice's date, time, card, and merchant, contact and memo when it has them;
        refunds of the notice pay back the entry. One undoable change; its id, or None
        when the two are not a question."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            if (notice_id, entered_id) not in _questions(connection):
                return None
            entered = connection.execute(
                "SELECT * FROM movement WHERE id = ?", (entered_id,)
            ).fetchone()
            before = _rows_of(connection, notice_id)
            before["movement"].insert(0, dict(entered))
            before["split"] += [
                dict(row)
                for row in connection.execute(
                    "SELECT * FROM split WHERE refund_of_id = ?", (notice_id,)
                )
            ]
            connection.execute(
                "UPDATE split SET refund_of_id = ? WHERE refund_of_id = ?",
                (entered_id, notice_id),
            )
            connection.execute(
                """
                UPDATE movement SET source = n.source, date = n.date, time = n.time,
                       card_id = n.card_id, merchant = coalesce(n.merchant, movement.merchant),
                       contact = coalesce(n.contact, movement.contact),
                       memo = coalesce(n.memo, movement.memo),
                       expected_refund_cents = coalesce(movement.expected_refund_cents,
                                                        n.expected_refund_cents)
                  FROM (SELECT * FROM movement WHERE id = :notice) n
                 WHERE movement.id = :entered
                """,
                {"notice": notice_id, "entered": entered_id},
            )
            connection.execute("DELETE FROM movement WHERE id = ?", (notice_id,))
            return _log_change(connection, "join", summary, before, changed_at)

    def remember_they_are_two(
        self, notice_id: int, entered_id: int, *, summary: str, changed_at: datetime
    ) -> int | None:
        """Remember that a notice and a hand entry are two movements, so the question
        is not asked again; one undoable change, its id, or None when the two are not
        a question."""
        with self._connect() as connection, connection:  # the second commits all
            connection.execute("BEGIN IMMEDIATE")
            if (notice_id, entered_id) not in _questions(connection):
                return None
            subject = f"{notice_id}-{entered_id}"
            connection.execute(
                "INSERT INTO remembered (kind, subject, happened_at) VALUES (?, ?, ?)",
                (THEY_ARE_TWO, subject, changed_at.strftime("%Y-%m-%d %H:%M")),
            )
            remembered = [{"kind": THEY_ARE_TWO, "subject": subject}]
            return _log_change(
                connection,
                "they_are_two",
                summary,
                {"remembered": remembered},
                changed_at,
            )


def _questions(connection: sqlite3.Connection) -> list[tuple[int, int]]:
    """Same account, direction and exact amount, dated within three days, as the
    automatic join with a statement line; each movement in one question at most, the
    nearest date first."""
    rows = connection.execute(
        """
        SELECT n.id, e.id
          FROM movement e
          JOIN movement n
            ON n.account_id = e.account_id AND n.amount_cents = e.amount_cents
           AND n.date BETWEEN date(e.date, '-3 days') AND date(e.date, '+3 days')
         WHERE e.source = 'manual' AND n.source = 'captured'
           AND e.pair_id IS NULL AND n.pair_id IS NULL
           AND NOT EXISTS (SELECT 1 FROM remembered
                            WHERE kind = :kind AND subject = n.id || '-' || e.id)
         ORDER BY e.id, abs(julianday(n.date) - julianday(e.date)), n.id
        """,
        {"kind": THEY_ARE_TWO},
    )
    questions: list[tuple[int, int]] = []
    asked: set[int] = set()
    for notice, entered in rows:
        if notice not in asked and entered not in asked:
            questions.append((notice, entered))
            asked |= {notice, entered}
    return questions
