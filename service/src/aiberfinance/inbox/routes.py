"""The API's inbox: what waits for a tap from the owner, and the answers to it."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import FastAPI, Query
from pydantic import StringConstraints

from aiberfinance.ai.port import AI
from aiberfinance.changes.schemas import Change
from aiberfinance.inbox.inbox import (
    choose_split,
    confirm_movement,
    expect_refund,
    move_to_account,
    propose_split,
    read_inbox,
    turn_into_transfer,
)
from aiberfinance.inbox.schemas import (
    AccountChoice,
    ExpectedRefund,
    Inbox,
    PaymentSplit,
    SplitChoice,
    TransferChoice,
)
from aiberfinance.shared.bounds import Id
from aiberfinance.store import Store

# '<expense id>:<cents>', both within the bounds of an Id and of PositiveCents.
TYPED = r"^\d{1,18}:\d{1,12}$"


def add_inbox_routes(
    app: FastAPI, store: Store, now: Callable[[], datetime], *, ai: AI | None
) -> None:
    @app.get("/api/inbox")
    def get_inbox() -> Inbox:
        return read_inbox(store, now().strftime("%Y-%m"))

    @app.get("/api/movements/{movement_id}/refund-candidates")
    def get_refund_candidates(
        movement_id: Id,
        q: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
        ticked: Annotated[list[Id] | None, Query()] = None,
        typed: Annotated[
            list[Annotated[str, StringConstraints(pattern=TYPED)]] | None, Query()
        ] = None,
    ) -> PaymentSplit:
        """q searches every expense by merchant or memo; ticked are the expenses to
        split the payment among; typed, '<expense id>:<cents>', what the owner typed
        for one."""
        return propose_split(store, movement_id, q, ticked or [], typed or [])

    @app.post("/api/movements/{movement_id}/confirm")
    def confirm(movement_id: Id) -> Change:
        return confirm_movement(store, movement_id, now(), ai)

    @app.put("/api/movements/{movement_id}/splits")
    def choose(movement_id: Id, choice: SplitChoice) -> Change:
        return choose_split(store, movement_id, choice, now(), ai)

    @app.put("/api/movements/{movement_id}/transfer")
    def make_transfer(movement_id: Id, choice: TransferChoice) -> Change:
        return turn_into_transfer(store, movement_id, choice, now(), ai)

    @app.put("/api/movements/{movement_id}/account")
    def move(movement_id: Id, choice: AccountChoice) -> Change:
        """Move a movement to the account it belongs to."""
        return move_to_account(store, movement_id, choice, now())

    @app.put("/api/movements/{movement_id}/expected-refund")
    def expect(movement_id: Id, expected: ExpectedRefund) -> Change:
        return expect_refund(store, movement_id, expected, now())
