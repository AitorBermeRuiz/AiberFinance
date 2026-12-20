"""The API's movements: finding, reading, entering and deleting them."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Literal

from fastapi import FastAPI, Query

from aiberfinance.ai.port import AI
from aiberfinance.changes.schemas import Change
from aiberfinance.movements.movements import (
    delete_movement,
    enter_movement,
    find_movements,
    read_movement_detail,
)
from aiberfinance.movements.schemas import HandEntry, Movement, MovementDetail
from aiberfinance.shared.bounds import MONTH, Id
from aiberfinance.store import Store


def add_movement_routes(
    app: FastAPI, store: Store, now: Callable[[], datetime], *, ai: AI | None
) -> None:
    @app.get("/api/movements")
    def get_movements(
        month: Annotated[str | None, Query(pattern=MONTH)] = None,
        account: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
        category: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
        status: Literal["pending", "confirmed"] | None = None,
        text: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
    ) -> list[Movement]:
        """Newest first; every filter given narrows the list, none lists all. text
        searches the merchant, contact, memo and display name."""
        return find_movements(
            store,
            month=month,
            account=account,
            category=category,
            status=status,
            text=text,
        )

    @app.get("/api/movements/{movement_id}")
    def get_movement(movement_id: Id) -> MovementDetail:
        return read_movement_detail(store, movement_id)

    @app.post("/api/movements")
    def enter(entry: HandEntry) -> Movement:
        return enter_movement(store, entry, now(), ai)

    @app.delete("/api/movements/{movement_id}")
    def delete(movement_id: Id) -> Change:
        return delete_movement(store, movement_id, now(), ai)
