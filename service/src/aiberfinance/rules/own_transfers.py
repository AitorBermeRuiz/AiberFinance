"""A statement line that names the owner is money moving between the owner's own accounts:
a transfer, never an expense or an income (ADR 0003). The owner's name is configuration."""

import unicodedata
from typing import Any

from aiberfinance.rules.proposals import Proposal
from aiberfinance.store import Store


def propose_own_transfer(
    store: Store, line: dict[str, Any], owner_name: str
) -> Proposal | None:
    """A transfer with the other bank when its line is already there, joined to a
    movement that pairs with this one; else with Inversiones, the savings. None when the
    line does not name the owner, or there is no account to transfer with."""
    made = line["movement"]
    if not (
        owner_name and made["contact"] and _words(made["contact"]) == _words(owner_name)
    ):
        return None
    other = store.unpaired_line_movement(
        line["account_id"], line["amount_cents"], made["day"]
    )
    if other is not None:
        return Proposal(
            None, "own_transfer", other_account_id=other[1], pair_with=other[0]
        )
    savings = store.savings_account()
    if savings is None:
        return None
    return Proposal(None, "own_transfer", other_account_id=savings)


def _words(name: str) -> set[str]:
    """The words of a name without case or accents, in any order: the bank writes
    "LOPEZ GARCIA ANA" for "Ana López García"."""
    plain = unicodedata.normalize("NFKD", name.casefold())
    return {
        w for w in "".join(c for c in plain if not unicodedata.combining(c)).split()
    }
