"""The inbox: everything that waits for a tap from the owner."""

from pydantic import BaseModel

from aiberfinance.store import Store


class InboxMovement(BaseModel):
    id: int


class Inbox(BaseModel):
    count: int
    movements: list[InboxMovement]


def read_inbox(store: Store) -> Inbox:
    movements = [InboxMovement(id=i) for i in store.pending_movement_ids()]
    return Inbox(count=len(movements), movements=movements)
