"""The inbox: everything that waits for a tap from the owner."""

from datetime import date, datetime

from pydantic import BaseModel

from aiberfinance.changes import Change
from aiberfinance.store import Store


class InboxSplit(BaseModel):
    amount_cents: int
    kind: str
    category: str | None


class InboxMovement(BaseModel):
    id: int
    account: str
    card: str | None  # the card's name; its last four digits never leave the store
    date: str
    time: str | None
    amount_cents: int
    merchant: str | None
    contact: str | None
    memo: str | None
    splits: list[InboxSplit]


class Inbox(BaseModel):
    count: int
    movements: list[InboxMovement]


class NoSuchMovement(Exception):
    pass


class NotPending(Exception):
    pass


def read_inbox(store: Store) -> Inbox:
    movements = [InboxMovement.model_validate(m) for m in store.pending_movements()]
    return Inbox(count=len(movements), movements=movements)


def confirm_movement(store: Store, movement_id: int, now: datetime) -> Change:
    movement = store.movement(movement_id)
    if movement is None:
        raise NoSuchMovement("Ese movimiento no existe.")
    summary = f"Confirmado {_describe(InboxMovement.model_validate(movement))}."
    change_id = store.confirm(movement_id, summary=summary, changed_at=now)
    if change_id is None:
        raise NotPending("Ese movimiento ya está confirmado.")
    return Change(change_id=change_id, summary=summary)


def _describe(movement: InboxMovement) -> str:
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
