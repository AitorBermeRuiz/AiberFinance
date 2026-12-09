"""The inbox: everything that waits for a tap from the owner."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from aiberfinance.changes import Change
from aiberfinance.movements import Movement, read_movement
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
    summary = f"Confirmado {_describe(read_movement(store, movement_id))}."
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
    summary = f"Confirmado {_describe(chosen)}."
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


def _describe(movement: Movement) -> str:
    """'SUPERMERCADO EJEMPLO ES 12,40 € del 03/11 en Otros'"""
    day = date.fromisoformat(movement.date).strftime("%d/%m")
    categories = ", ".join(s.category or "Reembolso" for s in movement.splits)
    who = movement.merchant or movement.contact
    if who is None:  # a transfer says neither who nor what
        who = "Sin comercio" if movement.amount_cents < 0 else "Sin contacto"
    return f"{who} {_euros(abs(movement.amount_cents))} del {day} en {categories}"


def _euros(cents: int) -> str:
    """123456 -> '1.234,56 €', without passing through a float."""
    return f"{cents // 100:,}".replace(",", ".") + f",{cents % 100:02d} €"
