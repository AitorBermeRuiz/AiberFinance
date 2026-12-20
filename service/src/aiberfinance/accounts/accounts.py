"""Accounts and cards: where the owner's money is, with the figures it starts from."""

import re
from collections.abc import Callable
from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from aiberfinance.changes.changes import Change
from aiberfinance.movements.movements import euros
from aiberfinance.shared.bounds import Cents, Id
from aiberfinance.store import Store

# A bank as a notice names it.
BANK = r"^[a-z0-9]{1,32}$"
# Without its surrounding spaces, as the exact-name lookups elsewhere need.
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)
]
CardKind = Literal["debit", "credit", "virtual"]


class Card(BaseModel):
    """Whether its last four digits are set, never which: they leave nowhere."""

    id: int
    kind: CardKind
    name: str
    last4_set: bool
    start_date: str
    opening_cents: int


class Account(BaseModel):
    id: int
    name: str
    kind: Literal["bank", "cash", "investments"]
    bank: str | None  # as the notices name it; none for cash and investments
    start_date: str
    opening_balance_cents: int
    balance_cents: int  # the opening balance plus the movements since the start date
    cards: list[Card]


class Accounts(BaseModel):
    accounts: list[Account]


class AccountToAdd(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    kind: Literal["bank", "cash", "investments"]
    bank: str | None = Field(default=None, pattern=BANK)
    start_date: date
    opening_balance_cents: Cents = 0


class AccountPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    kind: Literal["bank", "cash", "investments"] | None = None
    bank: str | None = Field(default=None, pattern=BANK)  # null clears it
    start_date: date | None = None
    opening_balance_cents: Cents | None = None


class NewCard(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_id: Id
    kind: CardKind
    name: Name
    # Checked by the operation, so that the refusal says what is wrong without echoing it.
    last4: str | None = Field(default=None, max_length=20)
    start_date: date
    opening_cents: Cents = 0  # a debit card has none


class CardPatch(BaseModel):
    """The digits are written once, so they are not here."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=60)
    start_date: date | None = None
    opening_cents: Cents | None = None


class NoSuchAccount(Exception):
    pass


class NoSuchCard(Exception):
    pass


class CannotSave(Exception):
    pass


class InvalidCard(Exception):
    pass


def read_accounts(store: Store) -> Accounts:
    cards = store.card_figures()
    return Accounts(
        accounts=[
            Account(
                **account,
                cards=[
                    Card.model_validate(c)
                    for c in cards
                    if c["account_id"] == account["id"]
                ],
            )
            for account in store.account_figures()
        ]
    )


def add_account(store: Store, new: AccountToAdd, now: datetime) -> Change:
    return _save_account(
        store,
        None,
        new.model_dump(mode="json"),
        lambda _, after: f"Añadida la cuenta «{after['name']}».",
        now,
    )


def change_account(
    store: Store, account_id: int, patch: AccountPatch, now: datetime
) -> Change:
    given = patch.model_dump(mode="json", exclude_unset=True)
    changes = {k: v for k, v in given.items() if v is not None or k == "bank"}
    return _save_account(store, account_id, changes, _what_changed, now)


def _what_changed(before: dict[str, Any], after: dict[str, Any]) -> str:
    said = [
        f"saldo inicial de {euros(before['opening_balance_cents'])} a "
        f"{euros(after['opening_balance_cents'])}"
        if after["opening_balance_cents"] != before["opening_balance_cents"]
        else None,
        f"empieza el {after['start_date']}"
        if after["start_date"] != before["start_date"]
        else None,
        f"ahora se llama «{after['name']}»"
        if after["name"] != before["name"]
        else None,
        "cambiado su tipo o su banco"
        if (after["kind"], after["bank"]) != (before["kind"], before["bank"])
        else None,
    ]
    return f"Cuenta «{before['name']}»: {', '.join(s for s in said if s) or 'sin cambios'}."


REFUSED = {
    "name_taken": "Ya hay una cuenta con ese nombre.",
    "kind_taken": "Solo puede haber una cuenta de efectivo y una de inversiones.",
    "kind_locked": "La cuenta de efectivo y la de inversiones no pueden cambiar de tipo.",
    "bank_on_non_bank": "Solo una cuenta de banco tiene banco.",
    "bank_taken": "Ya hay una cuenta de ese banco.",
}


def _save_account(
    store: Store,
    account_id: int | None,
    changes: dict[str, Any],
    summary: Callable[[dict[str, Any], dict[str, Any]], str],
    now: datetime,
) -> Change:
    outcome = store.save_account(account_id, changes, summary=summary, changed_at=now)
    if outcome == "no_account":
        raise NoSuchAccount("Esa cuenta no existe.")
    if isinstance(outcome, str):
        raise CannotSave(REFUSED[outcome])
    return Change(change_id=outcome[0], summary=outcome[1])


def add_card(store: Store, new: NewCard, now: datetime) -> Change:
    if new.last4 is not None and not re.fullmatch(r"[0-9]{4}", new.last4):
        raise InvalidCard("Los últimos dígitos de la tarjeta son cuatro cifras.")
    fields = new.model_dump(mode="json")
    fields["opening_cents"] = 0 if new.kind == "debit" else new.opening_cents
    outcome = store.save_card(
        None,
        fields,
        summary=lambda _: f"Añadida la tarjeta «{new.name}».",
        changed_at=now,
    )
    if outcome == "no_account":
        raise NoSuchAccount("Esa cuenta no existe.")
    if outcome == "second_card":
        raise CannotSave(
            "Esa cuenta ya tiene una tarjeta de ese tipo: de momento los extractos "
            "solo se pueden emparejar con una tarjeta de crédito y una virtual por cuenta."
        )
    if outcome == "digits_taken":
        raise CannotSave("Ya hay una tarjeta de ese banco con esas cifras.")
    assert not isinstance(outcome, str)
    return Change(change_id=outcome[0], summary=outcome[1])


def change_card(store: Store, card_id: int, patch: CardPatch, now: datetime) -> Change:
    outcome = store.save_card(
        card_id,
        patch.model_dump(mode="json", exclude_none=True),
        summary=lambda card: f"Tarjeta «{(card or {})['name']}» cambiada.",
        changed_at=now,
    )
    if isinstance(outcome, str):  # no_card: the only refusal of a change
        raise NoSuchCard("Esa tarjeta no existe.")
    return Change(change_id=outcome[0], summary=outcome[1])
