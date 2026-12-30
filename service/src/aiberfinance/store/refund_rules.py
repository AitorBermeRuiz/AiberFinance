"""Search pending payments again when an expense arrives."""

import json
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from aiberfinance.shared.merchant_names import memo_misspells, memo_spells, names_of
from aiberfinance.store import Store
from aiberfinance.store.changes import _log_change, _restore, _rows_of
from aiberfinance.store.incoming_rules import Proposed, apply_payment, release_payment
from aiberfinance.store.pay_back import EARLY_DAYS

type Search = Callable[[Store, dict[str, Any]], Proposed]
type Rows = dict[str, list[dict[str, Any]]]


class _Transaction(Store):
    """The store as an open transaction sees it: its reads see what is not committed."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        yield self.connection


def _decision(rows: Rows) -> list[dict[str, Any]]:
    """Compare the current splits, latest code proposal and AI parts as read.
    Applying a rule can leave older code proposals behind. Ignore status: the
    same rule proposal still needs owner approval after its expense was deleted."""
    code = [p for p in rows["proposal"] if p["author"] == "code"]
    ai = [p for p in rows["proposal"] if p["author"] == "ai"]
    return [
        {k: v for k, v in row.items() if k not in ("id", "created_at")}
        for row in rows["split"] + code[-1:] + ai
    ]


def waiting_payments(
    connection: sqlite3.Connection, expense_id: int
) -> list[sqlite3.Row]:
    """The pending payments an expense just arrived may pay back, to search again:
    within 30 days, matching refund rules first, then oldest first. One dated before the
    expense only when a refund rule names the merchant, or its memo a few days before."""
    connection.row_factory = sqlite3.Row
    payments = connection.execute(
        """
        SELECT p.id, p.account_id, p.source, p.date, p.time, p.amount_cents,
               p.merchant, p.memo, p.contact, e.merchant AS expense_merchant,
               p.date >= e.date OR r.id IS NOT NULL AS concerned,
               p.date >= date(e.date, :early) AS near
          FROM movement e JOIN movement p ON p.status = 'pending'
           AND p.amount_cents > 0 AND p.pair_id IS NULL  -- a transfer side pays none
           AND p.date BETWEEN date(e.date, '-30 days') AND date(e.date, '+30 days')
          LEFT JOIN rule r ON r.kind = 'refund'
           AND casefold(p.contact) = casefold(r.match_text)
           AND p.amount_cents = r.amount_cents
           AND instr(casefold(e.merchant), casefold(r.refund_merchant)) > 0
         WHERE e.id = :expense
         ORDER BY r.id IS NULL, p.date, p.time, p.id
        """,
        {"expense": expense_id, "early": f"-{EARLY_DAYS} days"},
    ).fetchall()
    rules = _Transaction(connection).rules()

    def named(payment: sqlite3.Row) -> bool:
        # A shop's refund is searched by its shop, never by a memo.
        if payment["merchant"] or not (payment["memo"] and payment["expense_merchant"]):
            return False
        names = names_of(payment["expense_merchant"], rules)
        return memo_spells(payment["memo"], names) or memo_misspells(
            payment["memo"], names
        )

    return [p for p in payments if p["concerned"] or (p["near"] and named(p))]


def payments_naming(
    connection: sqlite3.Connection, expense_id: int
) -> list[sqlite3.Row]:
    """The pending payments proposed as paying back this expense, by the code or by the
    AI beside it, to search again once it is no expense; the oldest first."""
    return connection.execute(
        """
        SELECT p.* FROM movement p
         WHERE p.status = 'pending'
           AND p.pair_id IS NULL  -- made a transfer, it keeps its old proposal
           AND (EXISTS (SELECT 1 FROM split s
                         WHERE s.movement_id = p.id AND s.refund_of_id = :expense)
                OR EXISTS (SELECT 1 FROM proposal r
                            WHERE r.movement_id = p.id AND r.refund_of_id = :expense))
         ORDER BY p.date, p.time, p.id
        """,
        {"expense": expense_id},
    ).fetchall()


def pay_back_waiting(
    connection: sqlite3.Connection,
    expense_id: int,
    *,
    propose: Search,
    expense: str,
    changed_at: datetime,
) -> int | None:
    """Revisit the 30-day window, matching rules first, then oldest first. Only a
    matching refund rule, or for a few days a memo that names the merchant, can reach
    forward from a payment to a later expense."""
    waiting = waiting_payments(connection, expense_id)
    before: Rows = {"movement": [], "split": [], "proposal": []}
    only_rules = search_again(connection, waiting, propose, changed_at, before)
    if not before["movement"]:
        return None
    if only_rules:
        summary = f"Reembolso de {expense} por una regla tuya."
        action = "rule_refund"
    else:
        summary = f"Propuestas de reembolso actualizadas al llegar {expense}."
        action = "refund_search"
    return _log_change(
        connection, action, summary, before, changed_at, expense_id=expense_id
    )


def revisit_claims(
    connection: sqlite3.Connection,
    claimants: list[int],
    changed_at: datetime,
    before: Rows,
    *,
    propose: Search,
) -> None:
    """Search each other pending payment once, after all claims are in place."""
    payments = connection.execute(
        """
        WITH claiming AS (SELECT value FROM json_each(?))
        SELECT p.* FROM movement p
         WHERE p.status = 'pending' AND p.id NOT IN claiming
           AND p.id IN (
               SELECT other.movement_id FROM split claim
                 JOIN split other ON other.refund_of_id = claim.refund_of_id
                WHERE claim.movement_id IN claiming)
         ORDER BY p.date, p.time, p.id
        """,
        (json.dumps(claimants),),
    ).fetchall()
    search_again(connection, payments, propose, changed_at, before)


def payment_arrived(
    connection: sqlite3.Connection,
    payment_id: int,
    *,
    propose: Search,
    changed_at: datetime,
) -> int | None:
    connection.row_factory = sqlite3.Row
    before: Rows = {"movement": [], "split": [], "proposal": []}
    # Here, not above: below_zero searches with this module.
    from aiberfinance.store.below_zero import keep_above_zero

    revisit_claims(connection, [payment_id], changed_at, before, propose=propose)
    # Proposed before the store was locked, it may have lost its room meanwhile.
    keep_above_zero(connection, changed_at, before, propose=propose)
    if not before["movement"]:
        return None
    return _log_change(
        connection,
        "refund_search",
        "Propuestas de reembolso actualizadas al llegar otro pago.",
        before,
        changed_at,
        # The existing arrival marker identifies the triggering movement.
        expense_id=payment_id,
    )


def _before_arrival(connection: sqlite3.Connection, expense_id: int) -> dict[int, Rows]:
    """Deleting the last entry immediately reverses its search too. A later
    movement (even without a log entry) or change invalidates that snapshot."""
    last = connection.execute(
        """
        SELECT before_json FROM change_log
         WHERE id = (SELECT max(id) FROM change_log)
           AND before_json ->> '$.expense_id' = :expense
           AND :expense = (SELECT max(id) FROM movement)
        """,
        {"expense": expense_id},
    ).fetchone()
    if not last:
        return {}
    logged = json.loads(last[0])
    payments: dict[int, Rows] = {
        m["id"]: {"movement": [m], "split": [], "proposal": []}
        for m in logged["movement"]
    }
    for table in ("split", "proposal"):
        for row in logged[table]:
            if "movement_id" in row:
                payments[row["movement_id"]][table].append(row)
    return payments


def _put_back(connection: sqlite3.Connection, original: Rows, before: Rows) -> None:
    """Reuse the original rows, including proposal dates, when reversing arrival."""
    payment_id = original["movement"][0]["id"]
    for table in ("split", "proposal"):
        connection.execute(f"DELETE FROM {table} WHERE movement_id = ?", (payment_id,))
        for row in original[table]:
            _restore(connection, table, row)
            before[table].append({"id": row["id"]})


def redirect_refunds(
    connection: sqlite3.Connection,
    expense_id: int,
    changed_at: datetime,
    before: Rows,
    *,
    propose: Search,
) -> None:
    """Reverse an immediate arrival, or redirect a deleted expense's refunds."""
    payments = connection.execute(
        """
        SELECT p.* FROM movement p
         WHERE p.id IN (SELECT movement_id FROM split WHERE refund_of_id = ?)
         ORDER BY p.date, p.time, p.id
        """,
        (expense_id,),
    ).fetchall()
    originals = _before_arrival(connection, expense_id)
    affected = {p["id"] for p in payments}
    # Each payment logs its own proposals, including those pointing here.
    before["proposal"] = [
        p
        for p in before["proposal"]
        if p["movement_id"] not in affected and p["movement_id"] not in originals
    ]
    # A new expense can change the reason or alternative of an unrelated payment.
    for payment_id in originals.keys() - affected:
        for table, rows in _rows_of(connection, payment_id).items():
            before[table] += rows
        _restore(connection, "movement", originals[payment_id]["movement"][0])
        _put_back(connection, originals[payment_id], before)
    # None of their old decisions should count as confirmed contact memory.
    connection.executemany(
        "UPDATE movement SET status = 'pending' WHERE id = ?",
        [(payment_id,) for payment_id in affected],
    )
    search_again(
        connection,
        payments,
        propose,
        changed_at,
        before,
        confirm_rule=False,
        originals=originals,
    )


def search_again(
    connection: sqlite3.Connection,
    payments: list[sqlite3.Row],
    propose: Search,
    changed_at: datetime,
    before: Rows,
    *,
    confirm_rule: bool = True,
    originals: dict[int, Rows] | None = None,
) -> bool:
    """Add changed payments to the caller's undo log. True if only rules decided."""
    store = _Transaction(connection)
    only_rules = True
    for payment in payments:
        payment_id = payment["id"]
        connection.execute("SAVEPOINT payment")
        rows = release_payment(connection, payment_id)
        if not confirm_rule:
            rows["movement"] = [dict(payment)]
        previous = _decision(rows)
        proposal = propose(store, dict(payment))
        original = originals.get(payment_id) if originals else None
        if original:
            # Immediate deletion reverses arrival, even if today's search differs.
            _put_back(connection, original, rows)
        else:
            # The reader shows all AI parts beside the code: replace the whole set.
            connection.execute(
                "DELETE FROM proposal WHERE movement_id = ?", (payment_id,)
            )
            apply_payment(
                connection,
                payment_id,
                payment["amount_cents"],
                proposal,
                changed_at.strftime("%Y-%m-%d %H:%M"),
                rows,
                confirm_rule=confirm_rule,
            )
        if previous == _decision(_rows_of(connection, payment_id)):
            connection.execute("ROLLBACK TO payment")
        else:
            only_rules = only_rules and proposal.basis == "rule"
            for table, logged in rows.items():
                before[table] += logged
        connection.execute("RELEASE payment")
    return only_rules
