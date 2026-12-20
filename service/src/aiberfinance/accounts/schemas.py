"""The accounts area's request and response models: what its endpoints take and give."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from aiberfinance.shared.bounds import Cents, Id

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
