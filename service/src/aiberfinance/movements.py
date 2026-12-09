"""Movements: each one as a screen reads it."""

from typing import Any

from pydantic import BaseModel

from aiberfinance.proposals import reason
from aiberfinance.store import Store


class Split(BaseModel):
    amount_cents: int
    kind: str
    category: str | None


class MovementProposal(BaseModel):
    """What the code proposed, as proposed: the owner's choice is in the splits."""

    basis: str
    reason: str  # one Spanish sentence


class Movement(BaseModel):
    id: int
    account: str
    card: str | None  # the card's name; its last four digits never leave the store
    date: str
    time: str | None
    amount_cents: int
    merchant: str | None
    contact: str | None
    memo: str | None
    status: str
    note: str | None  # the owner's, when choosing
    splits: list[Split]
    proposal: MovementProposal | None  # none for history entered without one

    @classmethod
    def from_store(cls, row: dict[str, Any]) -> "Movement":
        proposed = row["proposal"]
        if proposed is not None:
            proposed = MovementProposal(
                basis=proposed["basis"],
                reason=reason(
                    proposed["basis"],
                    proposed["category"],
                    row["merchant"],
                    row["memo"],
                ),
            )
        return cls.model_validate(row | {"proposal": proposed})


class NoSuchMovement(Exception):
    pass


def read_movement(store: Store, movement_id: int) -> Movement:
    movement = store.movement(movement_id)
    if movement is None:
        raise NoSuchMovement("Ese movimiento no existe.")
    return Movement.from_store(movement)
