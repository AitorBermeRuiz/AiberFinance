"""The inbox: everything that waits for a tap from the owner."""

from pydantic import BaseModel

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
    splits: list[InboxSplit]


class Inbox(BaseModel):
    count: int
    movements: list[InboxMovement]


def read_inbox(store: Store) -> Inbox:
    movements = [InboxMovement.model_validate(m) for m in store.pending_movements()]
    return Inbox(count=len(movements), movements=movements)
