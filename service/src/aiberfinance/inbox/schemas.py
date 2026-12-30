"""The inbox area's request and response models: what its endpoints take and give."""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from aiberfinance.backups.schemas import BackupReminder
from aiberfinance.capture.schemas import AdvanceNoticeQuestion, SameAsQuestion
from aiberfinance.movements.schemas import Movement
from aiberfinance.recurring.schemas import RepeatSuggestion
from aiberfinance.shared.bounds import Id, PositiveCents


class MonthTotals(BaseModel):
    """The month's personal expenses and income, pending movements counted as proposed."""

    month: str  # 'YYYY-MM'
    expenses_cents: int
    income_cents: int


class ExpenseGroup(BaseModel):
    """An expense with the incoming payments proposed for it. The expense may be
    confirmed already: it is here for the payments that wait."""

    expense: Movement
    payments: list[Movement]


class Inbox(BaseModel):
    count: int  # things to do: the pending movements and the cards that are not one
    movements: list[Movement]  # every pending movement, oldest first
    same_as: list[SameAsQuestion]  # its two movements are not in movements
    advance_notices: list[AdvanceNoticeQuestion]  # announced charges: no movement
    repeat_suggestions: list[RepeatSuggestion]  # «¿Se repite cada mes?»: no movement
    backup_not_done: BackupReminder | None  # «Copia sin hacer»
    backup_test_due: BackupReminder | None  # «Toca probar una copia»
    # The view by expense: the pending movements again, grouped. A payment split among
    # several expenses waits under each; the others are what no expense holds.
    by_expense: list[ExpenseGroup]
    others: list[Movement]
    month: MonthTotals


class Part(BaseModel):
    """A part of an incoming payment: the refund of an expense, or income in an income
    category."""

    model_config = ConfigDict(extra="forbid")

    amount_cents: PositiveCents
    refund_of: Id | None = None
    category: str | None = None

    @model_validator(mode="after")
    def one_choice(self) -> Self:
        if (self.category is None) == (self.refund_of is None):
            raise ValueError("name a category or the expense it pays back")
        return self


class ChosenPart(BaseModel):
    """A part the owner chose: a Part, or the refund of an expense category when no one
    expense is known."""

    model_config = ConfigDict(extra="forbid")

    amount_cents: PositiveCents
    refund_of: Id | None = None
    refund_category: str | None = None
    category: str | None = None
    asset: str | None = None  # what paid it: its income in Rentas always has one

    @model_validator(mode="after")
    def one_choice(self) -> Self:
        if [self.category, self.refund_of, self.refund_category].count(None) != 2:
            raise ValueError("name a category, or the expense or category it pays back")
        return self


class SplitChoice(BaseModel):
    """What the owner chose for a movement, and why if they wish: a category of its
    direction (an income category says money in is income), or, for money in, the
    expense or the expense category it pays back or the parts it is split into."""

    model_config = ConfigDict(extra="forbid")

    category: str | None = None
    refund_of: Id | None = None  # the expense it pays back
    refund_category: str | None = None  # else, the expense category it pays back
    parts: list[ChosenPart] | None = None
    asset: str | None = None  # of a category's income, as a part's is
    note: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def one_choice(self) -> Self:
        choices = [self.category, self.refund_of, self.refund_category, self.parts]
        if choices.count(None) != 3:
            raise ValueError("choose a category, what it pays back or parts")
        if self.parts is not None and self.asset is not None:
            raise ValueError("an asset goes in each part, not beside them")
        return self


class Candidate(BaseModel):
    """An expense a payment can be split among, with what it has left and is owed
    besides the payment's own refunds."""

    id: int
    date: str
    time: str | None
    merchant: str | None  # its memo when it has no merchant
    remaining_cents: int
    owed_cents: int | None
    ticked: bool


class PaymentSplit(BaseModel):
    """A payment split among the ticked expenses, as the service computes it."""

    amount_cents: int
    candidates: list[Candidate]
    parts: list[Part]
    split_cents: int  # what the parts sum


class AccountChoice(BaseModel):
    """The account a movement belongs to."""

    model_config = ConfigDict(extra="forbid")

    account: str


class TransferChoice(BaseModel):
    """The other account of a transfer: the app creates the other side there."""

    model_config = ConfigDict(extra="forbid")

    account: str


class ExpectedRefund(BaseModel):
    """How much of an expense the owner expects back: a fraction of what it cost, or an
    amount. Neither clears the mark."""

    model_config = ConfigDict(extra="forbid")

    fraction: Literal["1/2", "2/3", "3/4"] | None = None
    amount_cents: PositiveCents | None = None

    @model_validator(mode="after")
    def at_most_one(self) -> Self:
        if self.fraction is not None and self.amount_cents is not None:
            raise ValueError("give a fraction or an amount, not both")
        return self
