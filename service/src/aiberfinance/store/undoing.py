"""Undoing a change: put back the rows it touched, as they were, unless newer work holds them."""

import json
import sqlite3
from datetime import datetime
from typing import Any, Literal

from aiberfinance.store.account_rules import (
    _UNDO_REFUSAL,
    AccountInUse,
    AccountsCollide,
    account_problem,
)
from aiberfinance.store.category_room import months_below_zero
from aiberfinance.store.changes import (
    CATEGORY_ACTIONS,
    UNDOABLE_TABLES,
    ChangesStore,
    Settle,
    _restore,
    _rules_collide,
)
from aiberfinance.store.movements import REFUNDED


class UndoStore(ChangesStore):
    def undo(
        self, change_id: int, *, summary: str, changed_at: datetime, settle: Settle
    ) -> (
        int
        | Literal[
            "already_undone",
            "changed_after",
            "rule_changed_after",
            "is_an_undo",
            "refund_gone",
            "category_below_zero",
            "rules_collide",
            "lines_used_after",
            "refunded_after",
            "category_changed_after",
            "figures_changed_after",
            "used_after",
            "account_name_taken",
            "account_bank_taken",
            "account_kind_taken",
        ]
    ):
        """Put back the rows a change touched, as they were, and log the undo as a
        change of its own; its id. Refused when the change was already undone, when
        a later change touched one of its movements, rules or statement lines (a later
        upload holding them too) or a later payment pays back a movement it created,
        so newer work is kept,
        when it is an undo itself: the owner redoes the change instead, when a refund
        it puts back would point at an expense deleted since or pay back more than
        the expense cost, as other refunds took its place, when a category would end a
        month below zero, as refunds of it were confirmed since (settle moves out of the
        way those only proposed), or when a rule it puts
        back would equal one made since."""
        try:
            return self._undo(change_id, summary, changed_at, settle)
        # Raised inside the transaction, so nothing restored before it is kept.
        except _RefundGone:
            return "refund_gone"
        except _CategoryBelowZero:
            return "category_below_zero"
        except _RulesCollide:
            return "rules_collide"
        except _CategoryChanged:
            return "category_changed_after"
        except AccountsCollide as collision:
            return collision.reason
        except AccountInUse:
            return "used_after"
        except sqlite3.IntegrityError:
            # A name taken or a category used since: the foreign key or the unique
            # name refuses, and nothing restored before it is kept.
            change = self.change(change_id)
            if change is None or change.get("action") not in CATEGORY_ACTIONS:
                raise
            return "category_changed_after"

    def _undo(
        self, change_id: int, summary: str, changed_at: datetime, settle: Settle
    ) -> (
        int
        | Literal[
            "already_undone",
            "changed_after",
            "rule_changed_after",
            "lines_used_after",
            "refunded_after",
            "is_an_undo",
            "figures_changed_after",
            "category_changed_after",
        ]
    ):
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            # Until commit: the two sides of a transfer come back pointing at each other.
            connection.execute("PRAGMA defer_foreign_keys = ON")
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
                       (SELECT '$.movement' AS path UNION ALL SELECT '$.rule'
                        UNION ALL SELECT '$.statement_line'
                        UNION ALL SELECT '$.account' UNION ALL SELECT '$.card'
                        UNION ALL SELECT '$.category' UNION ALL SELECT '$.cap'
                        UNION ALL SELECT '$.asset') logged,
                       json_each(later.before_json, logged.path) theirs,
                       json_each(:before, logged.path) mine
                 WHERE later.id > :id
                   AND theirs.value -> '$.id' = mine.value -> '$.id'
                 LIMIT 1
                """,
                {"id": change_id, "before": before_json},
            ).fetchone()
            if touched_later:
                if touched_later["path"] == "$.movement":
                    return "changed_after"
                if touched_later["path"] == "$.rule":
                    return "rule_changed_after"
                if touched_later["path"] == "$.statement_line":
                    return "lines_used_after"
                if touched_later["path"] in ("$.category", "$.cap"):
                    return "category_changed_after"
                return "figures_changed_after"
            if connection.execute(
                """
                SELECT 1
                  FROM change_log later,
                       json_each(later.before_json, '$.loan_balance') theirs,
                       json_each(:before, '$.loan_balance') mine
                 WHERE later.id > :id
                   AND theirs.value ->> '$.asset_id' = mine.value ->> '$.asset_id'
                   AND theirs.value ->> '$.date' = mine.value ->> '$.date'
                 LIMIT 1
                """,
                {"id": change_id, "before": before_json},
            ).fetchone():
                return "figures_changed_after"
            if action == "undo":
                return "is_an_undo"
            if connection.execute(
                """
                WITH created AS (
                    SELECT m.value ->> '$.id' AS id FROM json_each(:before, '$.movement') m
                     WHERE (SELECT count(*) FROM json_each(m.value)) = 1)
                SELECT 1 FROM split s
                 WHERE s.refund_of_id IN created AND s.movement_id NOT IN created
                   AND s.id NOT IN (SELECT value ->> '$.id'
                                      FROM json_each(:before, '$.split'))
                """,
                {"before": before_json},
            ).fetchone():
                return "refunded_after"
            if connection.execute(
                """
                SELECT 1 FROM json_each(?, '$.split') logged
                 WHERE logged.value ->> '$.refund_of_id' IS NOT NULL
                   AND logged.value ->> '$.refund_of_id'
                       NOT IN (SELECT id FROM movement WHERE pair_id IS NULL
                               UNION ALL
                               SELECT value ->> '$.id' FROM json_each(?, '$.movement')
                                WHERE value ->> '$.amount_cents' < 0
                                  AND value ->> '$.pair_id' IS NULL)
                """,
                (before_json, before_json),
            ).fetchone():
                raise _RefundGone
            before: dict[str, list[dict[str, Any]]] = json.loads(before_json)
            before.pop("expense_id", None)
            movements = {row["id"] for row in before.get("movement", [])}
            rows_before_undo: dict[str, list[dict[str, Any]]] = {}
            for table, rows in before.items():
                if table == "remembered":  # what the change remembered is forgotten
                    for logged in rows:
                        connection.execute(
                            "DELETE FROM remembered WHERE kind = ? AND subject = ?",
                            (logged["kind"], logged["subject"]),
                        )
                    continue
                if table not in UNDOABLE_TABLES:
                    raise ValueError(f"change {change_id} holds rows of {table!r}")
                if table == "cap":  # no id: a cap is its category and month
                    _restore_caps(connection, rows)
                    continue
                if table == "loan_balance":  # no id: its asset and day
                    _restore_loan_balances(connection, rows)
                    continue
                rows_before_undo[table] = [
                    dict(row)
                    for row in connection.execute(
                        f"SELECT * FROM {table} WHERE id IN "
                        "(SELECT value ->> '$.id' FROM json_each(?))",
                        (json.dumps(rows),),
                    )
                ]
                if table == "card":  # the digits never enter the log
                    for kept in rows_before_undo[table]:
                        kept.pop("last4")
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
                        try:
                            _restore(connection, table, row)
                        except sqlite3.IntegrityError:
                            if table != "account":
                                raise
                            raise AccountsCollide("account_name_taken") from None
            # Deferred until commit: an account or card made by the change, which a
            # movement or file uses since, is found here, where the refusal can say so.
            if any(
                violation[2] in ("account", "card")
                for violation in connection.execute("PRAGMA foreign_key_check")
            ):
                raise AccountInUse
            for restored in before.get("account", []):
                if restored.keys() != {"id"}:
                    problem = account_problem(connection, restored["id"], restored)
                    if problem:
                        raise AccountsCollide(_UNDO_REFUSAL[problem])
            if _rules_collide(connection):
                raise _RulesCollide
            # A split, rule or proposal put back would sit in a category retired since.
            if connection.execute(
                """
                SELECT 1
                  FROM (SELECT value ->> '$.category_id' AS category_id
                          FROM json_each(:before, '$.split')
                        UNION ALL SELECT value ->> '$.category_id'
                          FROM json_each(:before, '$.rule')
                        UNION ALL SELECT value ->> '$.category_id'
                          FROM json_each(:before, '$.proposal')) put_back
                  JOIN category c ON c.id = put_back.category_id
                 WHERE c.retired_from_month IS NOT NULL
                 LIMIT 1
                """,
                {"before": before_json},
            ).fetchone():
                raise _CategoryChanged
            # Two names that differ only in case: a normal write refuses them, so does undo.
            if connection.execute(
                "SELECT 1 FROM category a JOIN category b ON a.id < b.id "
                "AND casefold(a.name) = casefold(b.name) LIMIT 1"
            ).fetchone():
                raise _CategoryChanged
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
            settle(connection, changed_at, rows_before_undo)
            if months_below_zero(connection):
                raise _CategoryBelowZero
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


def _restore_caps(connection: sqlite3.Connection, logged: list[dict[str, Any]]) -> None:
    """Put caps back: one logged with its category and month alone was created by the
    change, so it goes."""
    for cap in logged:
        if "amount_cents" not in cap:
            connection.execute(
                "DELETE FROM cap WHERE category_id = ? AND from_month = ?",
                (cap["category_id"], cap["from_month"]),
            )
        else:
            connection.execute(
                "INSERT INTO cap (category_id, from_month, amount_cents) "
                "VALUES (:category_id, :from_month, :amount_cents) "
                "ON CONFLICT (category_id, from_month) "
                "DO UPDATE SET amount_cents = excluded.amount_cents",
                cap,
            )


def _restore_loan_balances(
    connection: sqlite3.Connection, logged: list[dict[str, Any]]
) -> None:
    """Put loan balances back: one logged with its asset and day alone was created by
    the change, so it goes."""
    for balance in logged:
        if "amount_cents" not in balance:
            connection.execute(
                "DELETE FROM loan_balance WHERE asset_id = ? AND date = ?",
                (balance["asset_id"], balance["date"]),
            )
        else:
            connection.execute(
                "INSERT INTO loan_balance (asset_id, date, amount_cents) "
                "VALUES (:asset_id, :date, :amount_cents) "
                "ON CONFLICT (asset_id, date) "
                "DO UPDATE SET amount_cents = excluded.amount_cents",
                balance,
            )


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


class _RulesCollide(Exception):
    pass


class _RefundGone(Exception):
    pass


class _CategoryBelowZero(Exception):
    pass


class _CategoryChanged(Exception):
    pass
