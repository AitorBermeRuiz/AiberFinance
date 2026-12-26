"""The assets area's request and response models: what its endpoints take and give."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from aiberfinance.shared.bounds import NonNegativeCents


class Collected(BaseModel):
    date: str  # 'YYYY-MM-DD'
    category: str
    cents: int


class Paid(BaseModel):
    date: str  # 'YYYY-MM-DD'
    name: str
    cents: int  # what it cost once its refunds are taken off
    cost_cents: int  # before them
    refunded_cents: int
    yearly: bool  # a yearly payment: noted beside paid so an odd month explains itself


class Expected(BaseModel):
    name: str
    day: int
    cents: int


class AssetMonth(BaseModel):
    asset: str
    month: str  # 'YYYY-MM'
    sheets: bool  # its movements are totals of the old spreadsheet
    collected_cents: int
    collected: list[Collected]
    paid_cents: int  # net of refunds, whenever they arrive
    paid: list[Paid]
    planned_cents: (
        int | None
    )  # the cap of its categories; None without one or in a Sheets month
    expected_cents: int  # still to go out: listed under paid, never added to it
    expected: list[Expected]
    result_cents: int  # collected minus paid, below zero too
    result_with_expected_cents: int
    rent_not_collected: bool


class AssetFigures(BaseModel):
    """What the owner writes; one left out stays, a null unwrites it."""

    model_config = ConfigDict(extra="forbid")

    capital_cents: NonNegativeCents | None = None
    deposit_cents: NonNegativeCents | None = None


class LoanBalanceToWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount_cents: NonNegativeCents


class AssetReturn(BaseModel):
    months: list[str]  # the twelve last calendar months that have ended, oldest first
    months_missing: int  # of them, those the system has no data for the whole of
    capital_cents: int | None  # what the owner wrote; None until he does
    result_cents: int | None  # over the twelve months; None while any is missing
    percent: float | None  # None while a month is missing or there is no capital
    not_squared: list[
        str
    ]  # of the twelve, those not squared, bar Sheets months; empty while any is missing


class YearMonth(BaseModel):
    month: str  # 'YYYY-MM'
    collected_cents: int
    paid_cents: int
    result_cents: int
    in_progress: bool  # carries `*`, left out of the average
    # Carries `†`: totals of the old spreadsheet, left out of the total and the average
    # unless the year has nothing else.
    sheets: bool


class AssetYear(BaseModel):
    asset: str
    year: int
    years: list[int]  # up to this one, which is always there, and those with movements
    months: list[YearMonth]  # up to the month in progress: none ahead
    only_sheets: bool  # nothing but Sheets months: the total and the average are theirs
    total_cents: int  # of every row not left out, the month in progress included
    average_cents: int | None  # of the months over; None while there is none


Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


class LoanBalance(BaseModel):
    date: str  # 'YYYY-MM-DD'
    amount_cents: int


class Repaid(BaseModel):
    since: str  # the first balance's day
    cents: int  # what the balance fell since then, to the latest one


class Asset(BaseModel):
    id: int
    name: str
    fixed: bool  # the flat's: it cannot be removed
    # What the owner writes, null until he does: the screen says «Sin apuntar», never 0.
    capital_cents: int | None
    deposit_cents: int | None
    loan_balances: list[LoanBalance]  # oldest first
    repaid: Repaid | None  # from two balances on


class Assets(BaseModel):
    assets: list[Asset]


class NewAsset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Text
