"""Joining an uploaded statement line with the movement it is of, and what the movement
takes from its line."""

import sqlite3
from collections.abc import Callable
from datetime import date
from typing import Any

from aiberfinance.store.rules import confirm_by_rule

# Whether the line (its merchant and contact) names the movement (a row).
type NamesIt = Callable[[dict[str, Any], dict[str, Any]], bool]


def _join(
    connection: sqlite3.Connection,
    line_id: int,
    row: dict[str, Any],
    names_it: NamesIt,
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
    names_it: NamesIt,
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
