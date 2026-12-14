"""The owner's changes, each logged with the rows it touched, and undoing them."""

import json
import sqlite3
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal

from aiberfinance.store.base import StoreBase
from aiberfinance.store.movements import CONFIRMED_BESIDES, REFUNDED

type Claims = Callable[
    [sqlite3.Connection, list[int], datetime, dict[str, list[dict[str, Any]]]], None
]

# The tables a change log entry may hold rows of; their names are spliced into SQL.
UNDOABLE_TABLES = frozenset({"rule", "movement", "split", "proposal"})


class ChangesStore(StoreBase):
    def confirm(
        self, movement_id: int, *, summary: str, changed_at: datetime, claims: Claims
    ) -> int | None:
        """Confirm a pending movement and log the change for undo; the change id, or
        None when the movement is not pending."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            # The write lock from the start, so nothing changes the row once read.
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM movement WHERE id = ? AND status = 'pending'",
                (movement_id,),
            ).fetchone()
            if row is None:
                return None
            connection.execute(
                "UPDATE movement SET status = 'confirmed' WHERE id = ?", (movement_id,)
            )
            before = {"movement": [dict(row)], "split": [], "proposal": []}
            if row["amount_cents"] > 0:
                claims(connection, [movement_id], changed_at, before)
            return _log_change(connection, "confirm", summary, before, changed_at)

    def expect_refund(
        self,
        movement_id: int,
        *,
        expected_cents: int | None,
        summary: str,
        changed_at: datetime,
    ) -> int | None:
        """Mark a movement expected refund with that amount, or clear the mark with
        None, and log the change for undo; the change id, or None when there is no
        such movement. Pending or confirmed, it stays as it was."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM movement WHERE id = ?", (movement_id,)
            ).fetchone()
            if row is None:
                return None
            connection.execute(
                "UPDATE movement SET expected_refund_cents = ? WHERE id = ?",
                (expected_cents, movement_id),
            )
            before = {"movement": [dict(row)]}
            return _log_change(connection, "expect_refund", summary, before, changed_at)

    def choose_split(
        self,
        movement_id: int,
        *,
        parts: list[tuple[str | None, int | None, int]],
        note: str | None,
        claims: Claims,
        summary: str,
        changed_at: datetime,
    ) -> (
        int
        | Literal["no_movement"]
        | tuple[Literal["no_category", "no_expense", "does_not_fit"], int]
    ):
        """Make the splits of a movement the parts the owner chose and confirm the
        movement with the owner's note, pending or not, logging the change for undo;
        the change id, or what is wrong with a part and its index. Each part is
        (category, refund_of, amount_cents): a category of the movement's direction,
        expense for money out and income for money in, or refund_of: the expense it
        pays back, which needs that much left besides what this payment paid of it."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            found = connection.execute(
                "SELECT amount_cents FROM movement WHERE id = ?", (movement_id,)
            ).fetchone()
            if found is None:
                return "no_movement"
            kind = "expense" if found["amount_cents"] < 0 else "income"
            splits: list[tuple[int, str, int | None, int | None]] = []
            for index, (category, refund_of, cents) in enumerate(parts):
                if refund_of is None:
                    chosen = connection.execute(
                        "SELECT id FROM category WHERE name = ? AND kind = ?",
                        (category, kind),
                    ).fetchone()
                    if chosen is None:
                        return "no_category", index
                    splits.append((cents, kind, chosen["id"], None))
                    continue
                expense = connection.execute(
                    f"""
                    SELECT -m.amount_cents - {CONFIRMED_BESIDES} AS left
                      FROM movement m
                      JOIN split s ON s.movement_id = m.id AND s.kind = 'expense'
                     WHERE m.id = :expense
                    """,
                    {"payment": movement_id, "expense": refund_of},
                ).fetchone()
                if expense is None:
                    return "no_expense", index
                if expense["left"] < cents:
                    return "does_not_fit", index
                splits.append((cents, "refund", None, refund_of))
            before = _rows_of(connection, movement_id)
            connection.execute(
                "DELETE FROM split WHERE movement_id = ?", (movement_id,)
            )
            for split in splits:
                cursor = connection.execute(
                    "INSERT INTO split (movement_id, amount_cents, kind, category_id, "
                    "refund_of_id) VALUES (?, ?, ?, ?, ?)",
                    (movement_id, *split),
                )
                # Logged by its id alone, undo deletes it: this change created it.
                before["split"].append({"id": cursor.lastrowid})
            connection.execute(
                "UPDATE movement SET status = 'confirmed', note = ? WHERE id = ?",
                (note, movement_id),
            )
            if kind == "income":
                claims(connection, [movement_id], changed_at, before)
            return _log_change(connection, "correct", summary, before, changed_at)

    def delete(
        self,
        movement_id: int,
        *,
        summary: str,
        changed_at: datetime,
        redirect: Callable[
            [sqlite3.Connection, int, datetime, dict[str, list[dict[str, Any]]]], None
        ],
    ) -> int | None:
        """Delete a movement and redirect its refunds in one undoable change."""
        # shortcut: a transfer pair pointing at it fails the foreign key; handle it
        # when transfers create such rows.
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            before = _rows_of(connection, movement_id)
            if not before["movement"]:
                return None
            if before["movement"][0]["amount_cents"] < 0:
                # The search must no longer see this expense, even before its
                # refunds have moved and the foreign key allows deletion.
                connection.execute(
                    "DELETE FROM split WHERE movement_id = ?", (movement_id,)
                )
            redirect(connection, movement_id, changed_at, before)
            connection.execute("DELETE FROM movement WHERE id = ?", (movement_id,))
            return _log_change(connection, "delete", summary, before, changed_at)

    def change(self, change_id: int) -> dict[str, Any] | None:
        """One change log entry without its rows; None when there is no such change."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                "SELECT id, changed_at, action, summary, undone_at FROM change_log "
                "WHERE id = ?",
                (change_id,),
            ).fetchone()
            return dict(row) if row else None

    def recent_changes(self, limit: int) -> list[dict[str, Any]]:
        """The latest change log entries without their rows, newest first."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            # By id: changed_at has minutes only, so changes in one minute would tie.
            rows = connection.execute(
                "SELECT id, changed_at, summary, undone_at IS NOT NULL AS undone, "
                "action = 'undo' AS is_undo "
                "FROM change_log ORDER BY id DESC LIMIT ?",
                (limit,),
            )
            return [dict(row) for row in rows]

    def undo(
        self, change_id: int, *, summary: str, changed_at: datetime
    ) -> (
        int
        | Literal[
            "already_undone",
            "changed_after",
            "rule_changed_after",
            "is_an_undo",
            "refund_gone",
            "rules_collide",
        ]
    ):
        """Put back the rows a change touched, as they were, and log the undo as a
        change of its own; its id. Refused when the change was already undone, when
        a later change touched one of its movements or rules, so newer work is kept,
        when it is an undo itself: the owner redoes the change instead, when a refund
        it puts back would point at an expense deleted since or pay back more than
        the expense cost, as other refunds took its place, or when a rule it puts
        back would equal one made since."""
        try:
            return self._undo(change_id, summary, changed_at)
        # Raised inside the transaction, so nothing restored before it is kept.
        except _RefundGone:
            return "refund_gone"
        except _RulesCollide:
            return "rules_collide"

    def _undo(
        self, change_id: int, summary: str, changed_at: datetime
    ) -> (
        int
        | Literal["already_undone", "changed_after", "rule_changed_after", "is_an_undo"]
    ):
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            action, undone_at, before_json = connection.execute(
                "SELECT action, undone_at, before_json FROM change_log WHERE id = ?",
                (change_id,),
            ).fetchone()
            if undone_at is not None:
                return "already_undone"
            touched_later = connection.execute(
                """
                SELECT logged.path
                  FROM change_log later,
                       (SELECT '$.movement' AS path UNION ALL SELECT '$.rule') logged,
                       json_each(later.before_json, logged.path) theirs,
                       json_each(:before, logged.path) mine
                 WHERE later.id > :id
                   AND theirs.value -> '$.id' = mine.value -> '$.id'
                 LIMIT 1
                """,
                {"id": change_id, "before": before_json},
            ).fetchone()
            if touched_later:
                return (
                    "changed_after"
                    if touched_later["path"] == "$.movement"
                    else "rule_changed_after"
                )
            if action == "undo":
                return "is_an_undo"
            if connection.execute(
                """
                SELECT 1 FROM json_each(?, '$.split') logged
                 WHERE logged.value ->> '$.refund_of_id' IS NOT NULL
                   AND logged.value ->> '$.refund_of_id'
                       NOT IN (SELECT id FROM movement
                               UNION ALL
                               SELECT value ->> '$.id' FROM json_each(?, '$.movement')
                                WHERE value ->> '$.amount_cents' < 0)
                """,
                (before_json, before_json),
            ).fetchone():
                raise _RefundGone
            before: dict[str, list[dict[str, Any]]] = json.loads(before_json)
            before.pop("expense_id", None)
            movements = {row["id"] for row in before.get("movement", [])}
            rows_before_undo = {}
            for table, rows in before.items():
                if table not in UNDOABLE_TABLES:
                    raise ValueError(f"change {change_id} holds rows of {table!r}")
                rows_before_undo[table] = [
                    dict(row)
                    for row in connection.execute(
                        f"SELECT * FROM {table} WHERE id IN "
                        "(SELECT value ->> '$.id' FROM json_each(?))",
                        (json.dumps(rows),),
                    )
                ]
                existing = {row["id"] for row in rows_before_undo[table]}
                for logged in rows:
                    if logged.keys() == {"id"}:  # a row the change created
                        connection.execute(
                            f"DELETE FROM {table} WHERE id = ?", (logged["id"],)
                        )
                        continue
                    # An external proposal was logged only to restore its link.
                    # If a new decision replaced it, there is no link to restore.
                    if (
                        table == "proposal"
                        and logged["movement_id"] not in movements
                        and logged["id"] not in existing
                    ):
                        continue
                    row = (
                        _as_its_foreign_keys_left_it(connection, logged)
                        if table == "proposal"
                        else logged
                    )
                    if row is not None:
                        _restore(connection, table, row)
            if _rules_collide(connection):
                raise _RulesCollide
            over_refunded = connection.execute(
                f"""
                SELECT 1 FROM movement m
                 WHERE m.id IN (SELECT value ->> '$.refund_of_id'
                                  FROM json_each(:before, '$.split'))
                   AND {REFUNDED} > -m.amount_cents
                """,
                {"before": before_json},
            ).fetchone()
            if over_refunded:
                raise _RefundGone
            moment = changed_at.strftime("%Y-%m-%d %H:%M")
            connection.execute(
                "UPDATE change_log SET undone_at = ? WHERE id = ?", (moment, change_id)
            )
            cursor = connection.execute(
                "INSERT INTO change_log (changed_at, action, summary, before_json) "
                "VALUES (?, 'undo', ?, ?)",
                (moment, summary, json.dumps(rows_before_undo)),
            )
            assert cursor.lastrowid is not None
            return cursor.lastrowid


def _rows_of(
    connection: sqlite3.Connection, movement_id: int
) -> dict[str, list[dict[str, Any]]]:
    """A movement's rows and those pointing at it, in the order undo restores them.
    The proposals of refunds proposed for it too: deleting it unlinks them."""
    return {
        table: [
            dict(row)
            for row in connection.execute(
                f"SELECT * FROM {table} WHERE {where}",  # literals of this module
                {"id": movement_id},
            )
        ]
        for table, where in (
            ("movement", "id = :id"),
            ("split", "movement_id = :id"),
            ("proposal", "movement_id = :id OR refund_of_id = :id"),
        )
    }


def _as_its_foreign_keys_left_it(
    connection: sqlite3.Connection, proposal: dict[str, Any]
) -> dict[str, Any] | None:
    """A logged proposal as deleting a movement or a rule since would have left it:
    gone with its own movement, and naming no expense or rule that is gone (those
    links are hints)."""

    def exists(movement_id: int | None) -> bool:
        return movement_id is not None and bool(
            connection.execute(
                "SELECT 1 FROM movement WHERE id = ?", (movement_id,)
            ).fetchone()
        )

    if not exists(proposal["movement_id"]):
        return None
    if not exists(proposal["refund_of_id"]):
        proposal = {**proposal, "refund_of_id": None}
    if not connection.execute(
        "SELECT 1 FROM rule WHERE id = ?", (proposal["rule_id"],)
    ).fetchone():
        proposal = {**proposal, "rule_id": None}
    return proposal


def _rules_collide(connection: sqlite3.Connection) -> bool:
    """Two rules that read the same text, in any case, and the same amount or none:
    either would do what the other does. Expense rules read the merchant; income and
    refund rules the contact, so an income and a refund rule collide too."""
    return bool(
        connection.execute(
            """
            SELECT 1 FROM rule a JOIN rule b ON a.id < b.id
             WHERE (a.kind = 'expense') = (b.kind = 'expense')
               AND casefold(a.match_text) = casefold(b.match_text)
               AND a.amount_cents IS b.amount_cents
             LIMIT 1
            """
        ).fetchone()
    )


class _RefundGone(Exception):
    pass


class _RulesCollide(Exception):
    pass


def _log_change(
    connection: sqlite3.Connection,
    action: str,
    summary: str,
    before: dict[str, list[dict[str, Any]]],
    changed_at: datetime,
    *,
    expense_id: int | None = None,
) -> int:
    """Log a change with the rows it touched as they were; its id."""
    cursor = connection.execute(
        "INSERT INTO change_log (changed_at, action, summary, before_json) "
        "VALUES (?, ?, ?, ?)",
        (
            changed_at.strftime("%Y-%m-%d %H:%M"),
            action,
            summary,
            json.dumps(
                before if expense_id is None else before | {"expense_id": expense_id}
            ),
        ),
    )
    assert cursor.lastrowid is not None
    return cursor.lastrowid


def _restore(connection: sqlite3.Connection, table: str, row: dict[str, Any]) -> None:
    """Put a row back as it was: an upsert, never a REPLACE, whose delete would
    cascade to the rows that point at it. table is checked by the caller; the
    columns are the table's own, as the log stored them."""
    columns = ", ".join(row)
    updates = ", ".join(f"{column} = excluded.{column}" for column in row)
    connection.execute(
        f"INSERT INTO {table} ({columns}) VALUES ({', '.join('?' * len(row))}) "
        f"ON CONFLICT (id) DO UPDATE SET {updates}",
        tuple(row.values()),
    )
