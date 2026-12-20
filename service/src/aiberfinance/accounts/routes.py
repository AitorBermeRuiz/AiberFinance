"""The API's accounts and cards."""

from collections.abc import Callable
from datetime import datetime

from fastapi import FastAPI

from aiberfinance.accounts.accounts import (
    add_account,
    add_card,
    change_account,
    change_card,
    read_accounts,
)
from aiberfinance.accounts.schemas import (
    AccountPatch,
    Accounts,
    AccountToAdd,
    CardPatch,
    NewCard,
)
from aiberfinance.changes.schemas import Change
from aiberfinance.shared.bounds import Id
from aiberfinance.store import Store


def add_account_routes(app: FastAPI, store: Store, now: Callable[[], datetime]) -> None:
    @app.get("/api/accounts")
    def get_accounts() -> Accounts:
        return read_accounts(store)

    @app.post("/api/accounts")
    def post_account(new: AccountToAdd) -> Change:
        return add_account(store, new, now())

    @app.patch("/api/accounts/{account_id}")
    def patch_account(account_id: Id, patch: AccountPatch) -> Change:
        return change_account(store, account_id, patch, now())

    @app.post("/api/cards")
    def post_card(new: NewCard) -> Change:
        return add_card(store, new, now())

    @app.patch("/api/cards/{card_id}")
    def patch_card(card_id: Id, patch: CardPatch) -> Change:
        return change_card(store, card_id, patch, now())
