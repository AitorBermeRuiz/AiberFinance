"""Accounts and cards: where the owner's money is, with the figures it starts from."""

import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from aiberfinance.bounds import Cents, Id
from aiberfinance.changes import Change
from aiberfinance.movements import euros
from aiberfinance.store import Store

# A bank as a notice names it.
BANK = r"^[a-z0-9]{1,32}$"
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

    name: str = Field(min_length=1, max_length=60)
    kind: Literal["bank", "cash", "investments"]
    bank: str | None = Field(default=None, pattern=BANK)
    start_date: date
    opening_balance_cents: Cents = 0


class AccountPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=60)
    kind: Literal["bank", "cash", "investments"] | None = None
    bank: str | None = Field(default=None, pattern=BANK)  # null clears it
    start_date: date | None = None
    opening_balance_cents: Cents | None = None


class NewCard(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_id: Id
    kind: CardKind
    name: str = Field(min_length=1, max_length=60)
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
    fields = new.model_dump(mode="json")
    return _save_account(store, None, fields, f"Añadida la cuenta «{new.name}».", now)


def change_account(
    store: Store, account_id: int, patch: AccountPatch, now: datetime
) -> Change:
    current = next((a for a in store.account_figures() if a["id"] == account_id), None)
    if current is None:
        raise NoSuchAccount("Esa cuenta no existe.")
    given = patch.model_dump(mode="json", exclude_unset=True)
    fields = {
        k: current[k]
        for k in ("name", "kind", "bank", "start_date", "opening_balance_cents")
    } | {k: v for k, v in given.items() if v is not None or k == "bank"}
    said = [
        f"saldo inicial de {euros(current['opening_balance_cents'])} a "
        f"{euros(fields['opening_balance_cents'])}"
        if fields["opening_balance_cents"] != current["opening_balance_cents"]
        else None,
        f"empieza el {fields['start_date']}"
        if fields["start_date"] != current["start_date"]
        else None,
        f"ahora se llama «{fields['name']}»"
        if fields["name"] != current["name"]
        else None,
        "cambiado su tipo o su banco"
        if (fields["kind"], fields["bank"]) != (current["kind"], current["bank"])
        else None,
    ]
    detail = ", ".join(s for s in said if s) or "sin cambios"
    summary = f"Cuenta «{current['name']}»: {detail}."
    return _save_account(store, account_id, fields, summary, now)


def _save_account(
    store: Store,
    account_id: int | None,
    fields: dict[str, object],
    summary: str,
    now: datetime,
) -> Change:
    outcome = store.save_account(account_id, fields, summary=summary, changed_at=now)
    if outcome == "no_account":
        raise NoSuchAccount("Esa cuenta no existe.")
    if outcome == "name_taken":
        raise CannotSave("Ya hay una cuenta con ese nombre.")
    if outcome == "kind_taken":
        raise CannotSave(
            "Solo puede haber una cuenta de efectivo y una de inversiones."
        )
    if outcome == "bank_taken":
        raise CannotSave("Ya hay una cuenta de ese banco.")
    return Change(change_id=outcome, summary=summary)


def add_card(store: Store, new: NewCard, now: datetime) -> Change:
    if new.last4 is not None and not re.fullmatch(r"[0-9]{4}", new.last4):
        raise InvalidCard("Los últimos dígitos de la tarjeta son cuatro cifras.")
    fields = new.model_dump(mode="json")
    fields["opening_cents"] = 0 if new.kind == "debit" else new.opening_cents
    summary = f"Añadida la tarjeta «{new.name}»."
    outcome = store.save_card(None, fields, summary=summary, changed_at=now)
    if outcome == "no_account":
        raise NoSuchAccount("Esa cuenta no existe.")
    if outcome == "digits_taken":
        raise CannotSave("Ya hay una tarjeta de ese banco con esas cifras.")
    assert isinstance(outcome, int)
    return Change(change_id=outcome, summary=summary)


def change_card(store: Store, card_id: int, patch: CardPatch, now: datetime) -> Change:
    current = next((c for c in store.card_figures() if c["id"] == card_id), None)
    if current is None:
        raise NoSuchCard("Esa tarjeta no existe.")
    given = patch.model_dump(mode="json", exclude_none=True)
    fields = {k: current[k] for k in ("name", "start_date", "opening_cents")} | given
    if current["kind"] == "debit":
        fields["opening_cents"] = 0
    summary = f"Tarjeta «{current['name']}» cambiada."
    outcome = store.save_card(card_id, fields, summary=summary, changed_at=now)
    assert isinstance(outcome, int)
    return Change(change_id=outcome, summary=summary)
