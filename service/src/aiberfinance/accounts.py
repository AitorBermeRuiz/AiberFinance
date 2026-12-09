"""Accounts: where the owner's money is, as the screens name them."""

from typing import Literal

from pydantic import BaseModel

from aiberfinance.store import Store


class Account(BaseModel):
    """Name and kind only: a card's digits and an account's number never leave."""

    name: str
    kind: Literal["bank", "cash", "investments"]


class Accounts(BaseModel):
    accounts: list[Account]


def read_accounts(store: Store) -> Accounts:
    """For the "+" screen; editing accounts comes with the Accounts screen."""
    return Accounts(accounts=[Account.model_validate(a) for a in store.accounts()])
