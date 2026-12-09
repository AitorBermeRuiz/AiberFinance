"""The inbox: everything that waits for a tap from the owner."""

from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from aiberfinance.bounds import Id, PositiveCents
from aiberfinance.changes import Change
from aiberfinance.movements import (
    Movement,
    NoSuchMovement,
    describe,
    euros,
    read_movement,
)
from aiberfinance.store import Store
from aiberfinance.trimming import trimmed


class Inbox(BaseModel):
    count: int
    movements: list[Movement]


class NotPending(Exception):
    pass


class CannotChoose(Exception):
    pass


class InvalidChoice(Exception):
    pass


class SplitChoice(BaseModel):
    """What the owner chose for a movement, and why if they wish: a category of its
    direction (an income category says money in is income), or, for money in, the
    expense it pays back."""

    model_config = ConfigDict(extra="forbid")

    category: str | None = None
    refund_of: Id | None = None  # the expense it pays back
    note: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def one_choice(self) -> Self:
        if (self.category is None) == (self.refund_of is None):
            raise ValueError("choose a category or the expense it pays back")
        return self


class ExpectedRefund(BaseModel):
    """How much of an expense the owner expects back: a fraction of what it cost, or an
    amount. Neither clears the mark."""

    model_config = ConfigDict(extra="forbid")

    fraction: Literal["1/2", "2/3", "3/4"] | None = None
    amount_cents: PositiveCents | None = None

    @model_validator(mode="after")
    def at_most_one(self) -> Self:
        if self.fraction is not None and self.amount_cents is not None:
            raise ValueError("give a fraction or an amount, not both")
        return self


def read_inbox(store: Store) -> Inbox:
    movements = [Movement.from_store(m) for m in store.pending_movements()]
    return Inbox(count=len(movements), movements=movements)


def confirm_movement(store: Store, movement_id: int, now: datetime) -> Change:
    summary = f"Confirmado {describe(read_movement(store, movement_id))}."
    change_id = store.confirm(movement_id, summary=summary, changed_at=now)
    if change_id is None:
        raise NotPending("Ese movimiento ya está confirmado.")
    return Change(change_id=change_id, summary=summary)


def choose_split(
    store: Store, movement_id: int, choice: SplitChoice, now: datetime
) -> Change:
    """Correcting confirms: the movement becomes what the owner chose, pending or
    not."""
    chosen = read_movement(store, movement_id)
    if choice.refund_of is not None and chosen.amount_cents < 0:
        raise CannotChoose("Solo una entrada de dinero puede ser un reembolso.")
    # shortcut: takes the one split every movement has today; a payment split in parts
    # by hand needs its own choice, so change this when splitting arrives.
    split = chosen.splits[0]
    split.category, split.refund_of = choice.category, choice.refund_of
    summary = f"Confirmado {describe(chosen)}."
    outcome = store.choose_split(
        movement_id,
        category=choice.category,
        refund_of=choice.refund_of,
        note=trimmed(choice.note),
        summary=summary,
        changed_at=now,
    )
    if outcome == "no_movement":  # deleted between the read and the choice
        raise NoSuchMovement("Ese movimiento no existe.")
    if outcome == "no_category":
        kind = "gasto" if chosen.amount_cents < 0 else "ingreso"
        raise InvalidChoice(f"No hay ninguna categoría de {kind} «{choice.category}».")
    if outcome == "no_expense":
        raise InvalidChoice("No hay ningún gasto con ese número.")
    if outcome == "does_not_fit":
        assert choice.refund_of is not None
        left = read_movement(store, choice.refund_of).remaining_cents or 0
        raise CannotChoose(
            f"A ese gasto le quedan {euros(left)} por devolver: no cabe un reembolso "
            f"de {euros(chosen.amount_cents)}."
        )
    return Change(change_id=outcome, summary=summary)


def expect_refund(
    store: Store, movement_id: int, expected: ExpectedRefund, now: datetime
) -> Change:
    """Marking does not confirm: the expense waits in the inbox as it did."""
    expense = read_movement(store, movement_id)
    if not any(split.kind == "expense" for split in expense.splits):
        raise CannotChoose("Solo un gasto puede estar por cobrar.")
    cost = -expense.amount_cents
    cents = expected.amount_cents
    if expected.fraction is not None:
        numerator, denominator = map(int, expected.fraction.split("/"))
        # In integers, half a cent up: 1/2 of 12,35 € is 6,18 €.
        cents = (2 * cost * numerator + denominator) // (2 * denominator)
    if cents is None and expense.expected_refund_cents is None:
        # Logged, it would change nothing and still block undoing what came before it.
        raise CannotChoose("Ese gasto no está por cobrar.")
    if cents is None:
        summary = f"Ya no está por cobrar {describe(expense)}."
    elif cents > cost:
        raise InvalidChoice(f"No puedes esperar más de lo que costó: {euros(cost)}.")
    else:
        summary = f"Por cobrar {euros(cents)} de {describe(expense)}."
    change_id = store.expect_refund(
        movement_id, expected_cents=cents, summary=summary, changed_at=now
    )
    if change_id is None:  # deleted between the read and the mark
        raise NoSuchMovement("Ese movimiento no existe.")
    return Change(change_id=change_id, summary=summary)
