"""The owner's rules: which one classifies an expense, and writing them."""

import sqlite3
from datetime import datetime
from typing import Any, Literal, NamedTuple

from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import (
    Claims,
    Settle,
    _log_change,
    _rules_collide,
    _RulesCollide,
)
from aiberfinance.store.incoming_rules import MOST_SPECIFIC as INCOMING_RULE
from aiberfinance.store.incoming_rules import Propose, give_pending_payments


class Recurrence(NamedTuple):
    """What makes an expense rule a recurring payment, as the owner wrote it."""

    frequency: str
    month: int | None  # yearly only
    day: int
    amount_cents: int
    account: str
    from_month: str | None  # the first month it is expected; None keeps the rule's


# The expense rule for an expense at :merchant that cost :cost: the most specific of
# those it matches, one with that amount before one without, then the longer text.
# Bank text only: a NULL merchant (typed by the owner) matches none.
_MOST_SPECIFIC = """
    SELECT r.id, r.category_id, k.name AS category
      FROM rule r JOIN category k ON k.id = r.category_id
     WHERE r.kind = 'expense'
       AND instr(casefold(:merchant), casefold(r.match_text)) > 0
       AND (r.amount_cents IS NULL OR r.amount_cents = :cost)
     ORDER BY r.amount_cents IS NOT NULL DESC, length(r.match_text) DESC, r.id
     LIMIT 1
"""


def confirm_by_rule(
    connection: sqlite3.Connection,
    movement_id: int,
    text: str,
    moment: str,
    before: dict[str, list[dict[str, Any]]],
) -> bool:
    """Confirm a pending expense in the category of the most specific expense rule
    its bank text matches, logging its splits and the rule's proposal in before;
    False, touching nothing, when no rule matches or it has no expense split (a
    transfer side)."""
    splits = connection.execute(
        "SELECT * FROM split WHERE movement_id = ? AND kind = 'expense'", (movement_id,)
    ).fetchall()
    (amount,) = connection.execute(
        "SELECT amount_cents FROM movement WHERE id = ?", (movement_id,)
    ).fetchone()
    best = connection.execute(
        _MOST_SPECIFIC, {"merchant": text, "cost": -amount}
    ).fetchone()
    if best is None or not splits:
        return False
    connection.execute(
        "UPDATE movement SET status = 'confirmed' WHERE id = ?", (movement_id,)
    )
    for split in splits:
        before["split"].append(dict(split))
        connection.execute(
            "UPDATE split SET category_id = ? WHERE id = ?",
            (best["category_id"], split["id"]),
        )
        proposal = connection.execute(
            "INSERT INTO proposal (movement_id, author, basis, rule_id, amount_cents, "
            "kind, category_id, created_at) SELECT movement_id, 'code', 'rule', ?, "
            "amount_cents, kind, category_id, ? FROM split WHERE id = ?",
            (best["id"], moment, split["id"]),
        )
        before["proposal"].append({"id": proposal.lastrowid})
    return True


class RulesStore(StoreBase):
    def rules(self) -> list[dict[str, Any]]:
        """The owner's rules, by the name the owner reads."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT r.id, r.kind, r.match_text, r.amount_cents, r.display_name,
                       k.name AS category, a.name AS asset, r.refund_merchant,
                       r.frequency
                  FROM rule r
                  LEFT JOIN category k ON k.id = r.category_id
                  LEFT JOIN asset a ON a.id = r.asset_id
                 WHERE r.kind <> 'built_in'
                 ORDER BY casefold(coalesce(r.display_name, r.match_text)), r.id
                """
            )
            return [dict(row) for row in rows]

    def expense_rule(self, merchant: str, cost_cents: int) -> tuple[int, str] | None:
        """(id, category) of the rule that classifies such an expense; None when no
        rule does."""
        with self._connect() as connection:
            found = connection.execute(
                _MOST_SPECIFIC, {"merchant": merchant, "cost": cost_cents}
            ).fetchone()
            return (found[0], found[2]) if found else None

    def incoming_rule(self, contact: str, amount_cents: int) -> dict[str, Any] | None:
        """The income or refund rule for a payment of that amount from contact, with
        its id, kind, category, asset_id and refund_merchant: one with that amount
        before one without; None when no rule does."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            found = connection.execute(
                INCOMING_RULE, {"contact": contact, "amount": amount_cents}
            ).fetchone()
            return dict(found) if found else None

    def save_rule(
        self,
        rule_id: int | None,
        *,
        kind: str,
        match_text: str,
        amount_cents: int | None,
        display_name: str | None,
        category: str | None,
        asset: str | None,
        refund_merchant: str | None,
        propose: Propose,
        claims: Claims,
        settle: Settle,
        summary: str,
        changed_at: datetime,
        recurrence: Recurrence | None = None,
    ) -> (
        tuple[int, int, list[int]]
        | Literal[
            "no_rule",
            "no_category",
            "retired_category",
            "no_asset",
            "no_account",
            "collides",
        ]
    ):
        """Create a rule of that kind, or change rule_id, which keeps its kind. An
        expense rule confirms the pending expenses it matches, each in the category of
        the most specific rule that matches it; an income or refund rule gives the
        pending payments it decides what propose says. Confirmed ones are never
        touched. Logs the change for undo; (change id, rule id, the movements it
        confirmed). Refused
        when another rule reads the same text, in any case, and amount: an expense
        rule the merchant, an income or refund rule the contact. With a recurrence the
        rule is also a recurring payment; without one, a rule's frequency stays as it is."""
        try:
            return self._save_rule(
                rule_id,
                (kind, match_text, amount_cents, display_name, category),
                (asset, refund_merchant, propose),
                (claims, settle),
                summary,
                changed_at,
                recurrence,
            )
        except _RulesCollide:  # raised inside the transaction: nothing is kept
            return "collides"

    def _save_rule(
        self,
        rule_id: int | None,
        fields: tuple[str, str, int | None, str | None, str | None],
        income_or_refund: tuple[str | None, str | None, Propose],
        searches: tuple[Claims, Settle],
        summary: str,
        changed_at: datetime,
        recurrence: Recurrence | None,
    ) -> (
        tuple[int, int, list[int]]
        | Literal[
            "no_rule", "no_category", "retired_category", "no_asset", "no_account"
        ]
    ):
        moment = changed_at.strftime("%Y-%m-%d %H:%M")
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            kind, match_text, amount_cents, display_name, category = fields
            asset, refund_merchant, propose = income_or_refund
            claims, settle = searches
            chosen = connection.execute(
                "SELECT id, retired_from_month FROM category WHERE name = ? AND kind = ?",
                (category, kind),
            ).fetchone()
            if category is not None and chosen is None:
                return "no_category"
            if chosen is not None and chosen["retired_from_month"] is not None:
                return "retired_category"
            owned = connection.execute(
                "SELECT id FROM asset WHERE name = ?", (asset,)
            ).fetchone()
            if asset is not None and owned is None:
                return "no_asset"
            written = (
                recurrence
                and connection.execute(
                    "SELECT id FROM account WHERE name = ?", (recurrence.account,)
                ).fetchone()
            )
            if recurrence and written is None:
                return "no_account"
            values = (
                match_text,
                amount_cents,
                display_name,
                chosen and chosen["id"],
                owned and owned["id"],
                refund_merchant,
            )
            if rule_id is None:
                cursor = connection.execute(
                    "INSERT INTO rule (kind, match_text, amount_cents, display_name, "
                    "category_id, asset_id, refund_merchant, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (kind, *values, moment),
                )
                assert cursor.lastrowid is not None
                rule_id = cursor.lastrowid
                rule = {"id": rule_id}  # undo deletes a row logged by its id alone
            else:
                found = connection.execute(
                    "SELECT * FROM rule WHERE id = ? AND kind = ?", (rule_id, kind)
                ).fetchone()
                if found is None:
                    return "no_rule"
                rule = dict(found)
                connection.execute(
                    "UPDATE rule SET match_text = ?, amount_cents = ?, "
                    "display_name = ?, category_id = ?, asset_id = ?, "
                    "refund_merchant = ? WHERE id = ?",
                    (*values, rule_id),
                )
            if recurrence:
                connection.execute(
                    "UPDATE rule SET frequency = ?, month = ?, day = ?, "
                    "recurring_amount_cents = ?, account_id = ?, "
                    "from_month = coalesce(?, from_month), "
                    # Creating or marking starts it again; an edit leaves a stop alone.
                    "until_month = CASE WHEN ? IS NULL THEN until_month END "
                    "WHERE id = ?",
                    (
                        recurrence.frequency,
                        recurrence.month,
                        recurrence.day,
                        recurrence.amount_cents,
                        written and written["id"],
                        recurrence.from_month,
                        recurrence.from_month,
                        rule_id,
                    ),
                )
            if _rules_collide(connection):
                raise _RulesCollide
            before: dict[str, list[dict[str, Any]]] = {
                "rule": [rule],
                "movement": [],
                "split": [],
                "proposal": [],
            }
            matched = connection.execute(
                """
                SELECT m.* FROM movement m
                 WHERE :kind = 'expense' AND m.status = 'pending'
                   AND instr(casefold(m.merchant), casefold(:text)) > 0
                   AND (:amount IS NULL OR :amount = -m.amount_cents)
                 ORDER BY m.id
                """,
                {"kind": kind, "text": match_text, "amount": amount_cents},
            ).fetchall()
            for row in matched:
                if confirm_by_rule(
                    connection, row["id"], row["merchant"], moment, before
                ):
                    before["movement"].append(dict(row))
            confirmed = [m["id"] for m in before["movement"]]
            if kind != "expense":
                confirmed += give_pending_payments(
                    connection, rule_id, propose, moment, before
                )
                claimants = [m["id"] for m in before["movement"]]
                claims(connection, claimants, changed_at, before)
            settle(connection, changed_at, before)
            action = "create_rule" if rule.keys() == {"id"} else "change_rule"
            change_id = _log_change(connection, action, summary, before, changed_at)
            return change_id, rule_id, confirmed

    def delete_rule(
        self, rule_id: int, *, summary: str, changed_at: datetime
    ) -> int | None:
        """Delete an owner's rule and log it, with the proposals that name it (they
        stop naming it), for undo; the change id, or None when there is no such rule.
        Its movements stay as they are."""
        with self._connect() as connection, connection:  # the second commits all
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            rule = connection.execute(
                "SELECT * FROM rule WHERE id = ? AND kind <> 'built_in'", (rule_id,)
            ).fetchone()
            if rule is None:
                return None
            proposals = connection.execute(
                "SELECT * FROM proposal WHERE rule_id = ?", (rule_id,)
            ).fetchall()
            connection.execute("DELETE FROM rule WHERE id = ?", (rule_id,))
            before = {"rule": [dict(rule)], "proposal": [dict(p) for p in proposals]}
            return _log_change(connection, "delete_rule", summary, before, changed_at)
