"""The inbox: everything that waits for a tap from the owner."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from aiberfinance.changes import Change
from aiberfinance.movements import Movement, describe, read_movement
from aiberfinance.store import Store
from aiberfinance.trimming import trimmed


class Inbox(BaseModel):
    count: int
    movements: list[Movement]


class NotPending(Exception):
    pass


class NotAnExpense(Exception):
    pass


class NoSuchCategory(Exception):
    pass


class CategoryChoice(BaseModel):
    """What the owner chose for an expense: its category, and why if they wish."""

    model_config = ConfigDict(extra="forbid")

    category: str
    note: str | None = Field(default=None, max_length=500)


def read_inbox(store: Store) -> Inbox:
    movements = [Movement.from_store(m) for m in store.pending_movements()]
    return Inbox(count=len(movements), movements=movements)


def confirm_movement(store: Store, movement_id: int, now: datetime) -> Change:
    summary = f"Confirmado {describe(read_movement(store, movement_id))}."
    change_id = store.confirm(movement_id, summary=summary, changed_at=now)
    if change_id is None:
        raise NotPending("Ese movimiento ya está confirmado.")
    return Change(change_id=change_id, summary=summary)


def choose_category(
    store: Store, movement_id: int, choice: CategoryChoice, now: datetime
) -> Change:
    """Correcting confirms: the expense goes to the chosen category, pending or not."""
    chosen = read_movement(store, movement_id)
    if [split.kind for split in chosen.splits] != ["expense"]:
        raise NotAnExpense("Solo se puede cambiar la categoría de un gasto.")
    chosen.splits[0].category = choice.category
    summary = f"Confirmado {describe(chosen)}."
    change_id = store.choose_category(
        movement_id,
        category=choice.category,
        note=trimmed(choice.note),
        summary=summary,
        changed_at=now,
    )
    if change_id is None:
        raise NoSuchCategory(f"No hay ninguna categoría de gasto «{choice.category}».")
    return Change(change_id=change_id, summary=summary)
