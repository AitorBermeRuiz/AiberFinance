"""Income and refund rules: which one decides a payment, and giving the pending
payments a new or changed rule decides what it gives them."""

import sqlite3
from collections.abc import Callable
from datetime import date
from typing import TYPE_CHECKING, Any, Protocol

from aiberfinance.store.changes import _rows_of
from aiberfinance.store.movements import (
    AI_BASES,
    log_alternative,
    log_proposal,
    propose_transfer,
    write_splits,
)

if TYPE_CHECKING:
    from aiberfinance.store import Store

# The income or refund rule for a payment of :amount from :contact: one with that
# amount before one without. Rules of one contact and amount never collide.
MOST_SPECIFIC = """
    SELECT r.id, r.kind, k.name AS category, r.asset_id, r.refund_merchant
      FROM rule r LEFT JOIN category k ON k.id = r.category_id
     WHERE r.kind IN ('income', 'refund')
       AND casefold(r.match_text) = casefold(:contact)
       AND (r.amount_cents IS NULL OR r.amount_cents = :amount)
     ORDER BY r.amount_cents IS NOT NULL DESC
     LIMIT 1
"""


class Proposed(Protocol):
    """What a rule gives a payment, as the domain's Proposal says it."""

    @property
    def category(self) -> str | None: ...
    @property
    def basis(self) -> str: ...
    @property
    def refund_of(self) -> int | None: ...
    @property
    def refund_category(self) -> str | None: ...
    @property
    def parts(self) -> list[tuple[int | None, int]] | None: ...
    @property
    def asset_id(self) -> int | None: ...
    @property
    def rule_id(self) -> int | None: ...
    @property
    def ai_parts(self) -> list[tuple[int | None, int]] | None: ...
    @property
    def ai_failed(self) -> bool: ...
    @property
    def other_account_id(self) -> int | None: ...


# What a rule gives a payment: (the store as the transaction sees it, the rule as
# MOST_SPECIFIC reads it, the payment's day, its amount).
type Propose = Callable[[Store, dict[str, Any], date, int], Proposed]


def give_pending_payments(
    connection: sqlite3.Connection,
    rule_id: int,
    propose: Propose,
    created: str,
    before: dict[str, list[dict[str, Any]]],
) -> list[int]:
    """Give each pending payment the rule decides what propose says, the oldest first
    so each sees what the earlier took: confirmed when its basis is 'rule', pending
    when it needs the owner or waits for an expense, as capture leaves it. Adds the rows
    it touched to before, for undo; the ids of the payments it confirmed."""
    # Here, not above: refund_rules reads the Store this module is part of.
    from aiberfinance.store.refund_rules import _Transaction

    text, amount = connection.execute(
        "SELECT match_text, amount_cents FROM rule WHERE id = ?", (rule_id,)
    ).fetchone()
    payments = connection.execute(
        """
        SELECT id, date, amount_cents, contact FROM movement
         WHERE status = 'pending' AND amount_cents > 0 AND pair_id IS NULL
           AND casefold(contact) = casefold(:text)
           AND (:amount IS NULL OR amount_cents = :amount)
         ORDER BY date, time, id
        """,
        {"text": text, "amount": amount},
    ).fetchall()
    confirmed = []
    for payment_id, day, cents, contact in payments:
        rule = connection.execute(
            MOST_SPECIFIC, {"contact": contact, "amount": cents}
        ).fetchone()
        if rule[0] != rule_id:  # a rule with its amount decides it
            continue
        rows = release_payment(connection, payment_id)
        proposal = propose(
            _Transaction(connection), dict(rule), date.fromisoformat(day), cents
        )
        apply_payment(connection, payment_id, cents, proposal, created, rows)
        if proposal.basis == "rule":
            confirmed.append(payment_id)
        for table, logged in rows.items():
            before[table] += logged
    return confirmed


def release_payment(
    connection: sqlite3.Connection, payment_id: int
) -> dict[str, list[dict[str, Any]]]:
    """Save for undo and free only this payment's room before searching."""
    rows = _rows_of(connection, payment_id)
    connection.execute("DELETE FROM split WHERE movement_id = ?", (payment_id,))
    return rows


def apply_payment(
    connection: sqlite3.Connection,
    payment_id: int,
    cents: int,
    proposal: Proposed,
    created: str,
    rows: dict[str, list[dict[str, Any]]],
    *,
    confirm_rule: bool = True,
) -> None:
    """Apply a proposal to a released payment, logging the new rows for undo. A
    proposed transfer creates its other side, which undo deletes."""
    if proposal.other_account_id is not None:
        side, proposal_id = propose_transfer(
            connection,
            payment_id,
            proposal.other_account_id,
            proposal.basis,
            cents,
            created,
        )
        rows["movement"].append({"id": side})
        rows["proposal"].append({"id": proposal_id})
        return
    write_splits(
        connection,
        payment_id,
        "income",
        proposal.category,
        proposal.refund_of,
        proposal.refund_category,
        proposal.parts,
        cents,
        proposal.asset_id,
    )
    rows["split"] += [
        {"id": id_}  # undo deletes a row logged by its id alone
        for (id_,) in connection.execute(
            "SELECT id FROM split WHERE movement_id = ?", (payment_id,)
        )
    ]
    author = "ai" if proposal.basis in AI_BASES else "code"
    ids = log_proposal(
        connection, payment_id, author, proposal.basis, proposal.rule_id, created
    )
    ids += log_alternative(
        connection, payment_id, proposal.ai_parts, proposal.ai_failed, created
    )
    rows["proposal"] += [{"id": id_} for id_ in ids]
    if confirm_rule and proposal.basis == "rule":
        connection.execute(
            "UPDATE movement SET status = 'confirmed' WHERE id = ?", (payment_id,)
        )
