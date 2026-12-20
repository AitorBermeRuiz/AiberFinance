"""The rules area's request and response models: what its endpoints take and give."""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from aiberfinance.changes.schemas import Change
from aiberfinance.movements.schemas import Movement
from aiberfinance.shared.bounds import PositiveCents

RuleKind = Literal["expense", "income", "refund"]


class Rule(BaseModel):
    id: int
    kind: RuleKind
    # An expense's merchant contains it; an income or refund comes from this contact.
    # Either in any case.
    match_text: str
    amount_cents: int | None  # only a movement of exactly this amount
    display_name: str | None  # the owner's name for the merchant or the contact
    category: str | None  # None for a refund: it counts in its expense's
    asset: str | None  # income: the asset its rent comes from
    refund_merchant: str | None  # refund: pays back the latest expense at this merchant
    frequency: Literal["monthly", "yearly"] | None  # set: it is a recurring payment too
    sentence: str  # the rule as the owner reads it, in Spanish


class Rules(BaseModel):
    rules: list[Rule]


class RuleChange(Change):
    rule: Rule
    confirmed: list[Movement]  # the pending movements it confirmed


class RuleSuggestion(BaseModel):
    """The rule an expense suggests, to show the owner before creating it with POST
    rules."""

    match_text: str  # the merchant's name, without what varies between charges
    category: str
    sentence: str


class NewRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: RuleKind = "expense"
    match_text: str = Field(min_length=1, max_length=200)
    category: str | None = None
    amount_cents: PositiveCents | None = None
    display_name: str | None = Field(default=None, max_length=200)
    asset: str | None = None
    refund_merchant: str | None = Field(default=None, max_length=200)


class RulePatch(BaseModel):
    """What changes; what it leaves out stays. A null amount or display name clears
    it."""

    model_config = ConfigDict(extra="forbid")

    match_text: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = None
    amount_cents: PositiveCents | None = None
    display_name: str | None = Field(default=None, max_length=200)
    asset: str | None = None
    refund_merchant: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def keeps_text_and_category(self) -> Self:
        if any(
            getattr(self, field) is None
            for field in self.model_fields_set & {"match_text", "category"}
        ):
            raise ValueError("a rule always has a text and a category")
        return self
