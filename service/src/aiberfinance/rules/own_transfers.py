"""A statement line that names the owner is money moving between the owner's own accounts:
a transfer, never an expense or an income (ADR 0003). The owner's name is configuration.
The other bank's line may not name them: its amount and day tell it."""

import unicodedata
from collections import Counter
from collections.abc import Sequence
from itertools import groupby
from operator import itemgetter
from typing import Any, NamedTuple

from aiberfinance.rules.proposals import Proposal
from aiberfinance.store import Store


class OtherSides(NamedTuple):
    """What the lines of an upload, by their position in it, are the other side of."""

    paired: dict[int, Proposal]  # a transfer with the movement of the other bank's line
    tied: set[int]  # two are as near as each other: the owner says
    tied_with: set[int]  # the other bank's movements in those ties


def pair_own_transfers(
    store: Store, lines: Sequence[dict[str, Any]], owner_name: str
) -> OtherSides:
    """The lines of one bank that are the other side of a movement another bank's line
    brought: of the opposite amount, within three days, and one of the two names the
    owner. Of several the nearest pair goes first; at the same distance, none of them
    is paired. All the lines at once, so their order in the file does not matter."""
    near = sorted(
        (days, position, movement_id, account_id)
        for position, line in enumerate(lines)
        # A card's or a cash machine's line says itself what it is.
        if not (line["movement"]["card_id"] or line["movement"]["cash"])
        for movement_id, account_id, days in store.other_sides(
            line["account_id"],
            line["amount_cents"],
            line["movement"]["day"],
            names_owner=_names_owner(line, owner_name),
        )
    )
    sides = OtherSides({}, set(), set())
    settled: set[int] = set()  # the movements paired or tied
    for _, as_near in groupby(near, key=itemgetter(0)):
        left = [
            (position, movement_id, account_id)
            for _, position, movement_id, account_id in as_near
            if position not in sides.paired
            and position not in sides.tied
            and movement_id not in settled
        ]
        of_line = Counter(position for position, _, _ in left)
        of_movement = Counter(movement_id for _, movement_id, _ in left)
        for position, movement_id, account_id in left:
            settled.add(movement_id)
            if of_line[position] > 1 or of_movement[movement_id] > 1:
                sides.tied.add(position)
                sides.tied_with.add(movement_id)
                continue
            basis = (
                "own_transfer"
                if _names_owner(lines[position], owner_name)
                else "own_transfer_side"
            )
            sides.paired[position] = Proposal(
                None, basis, other_account_id=account_id, pair_with=movement_id
            )
    return sides


def propose_savings(
    store: Store, line: dict[str, Any], owner_name: str
) -> Proposal | None:
    """A transfer with Inversiones, the savings, for a line that names the owner and is
    no side of a transfer with the other bank. None when it does not name them, or
    there is no account to transfer with."""
    if not _names_owner(line, owner_name):
        return None
    savings = store.savings_account()
    if savings is None:
        return None
    return Proposal(None, "own_transfer", other_account_id=savings)


def _names_owner(line: dict[str, Any], owner_name: str) -> bool:
    contact = line["movement"]["contact"]
    return bool(owner_name and contact) and _words(contact) == _words(owner_name)


def _words(name: str) -> set[str]:
    """The words of a name without case or accents, in any order: the bank writes
    "LOPEZ GARCIA ANA" for "Ana López García"."""
    plain = unicodedata.normalize("NFKD", name.casefold())
    return {
        w for w in "".join(c for c in plain if not unicodedata.combining(c)).split()
    }
