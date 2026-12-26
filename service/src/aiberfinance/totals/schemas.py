"""The totals area's request and response models: what its endpoints take and give."""

from typing import Literal

from pydantic import BaseModel

from aiberfinance.budget.schemas import CategorySpent
from aiberfinance.statements.schemas import BalanceEquation, Reconciliation

Missing = Literal["unwritten", "before_start", "before_flat"]


class NetWorthPart(BaseModel):
    name: str
    kind: Literal["bank", "cash", "investments", "flat_capital", "loan_repaid"]
    cents: int | None  # None: missing, never 0
    missing: Missing | None
    start_date: (
        str | None
    )  # when it is missing «antes del arranque»: the account's start


class NetWorthYear(BaseModel):
    year: int
    as_of: str  # 'YYYY-MM-DD': 31 December, or today for the year in progress
    in_progress: bool  # carries `*`
    parts: list[NetWorthPart]
    # A closed year whose total carries the flat's capital as written today: the capital
    # has no date of its own.
    uses_todays_capital: bool
    # What is known: the parts that are not missing. 0 when every part is missing, which the
    # screen says as «Sin datos».
    total_cents: int
    # Worth the screen says it lacks, pointing to #103.
    missing_values: list[Literal["flat_value", "investments_value"]]


class NetWorth(BaseModel):
    years: list[NetWorthYear]  # the years with movements and this one, oldest first


class DaySpent(BaseModel):
    date: str  # 'YYYY-MM-DD'
    spent_cents: int  # from the 1st of the month to this day, included


class MonthSummary(BaseModel):
    month: str  # 'YYYY-MM'
    expenses_cents: int
    income_cents: int
    partial: bool  # the month in progress
    sheets: bool  # from the old spreadsheet: never compared with the others


class Difference(BaseModel):
    """Income less expenses of the month, never called savings."""

    personal_cents: int  # income without the assets' results, minus the expenses
    flat_cents: int  # the assets' result: collected minus paid, below zero too
    total_cents: int


class AssetResult(BaseModel):
    asset: str
    cents: int  # collected minus paid


class IncomeCategory(BaseModel):
    category: str
    cents: int  # with assets: their results added up, so below zero if they lost
    assets: list[AssetResult]  # only rent income is opened by asset


class Summary(BaseModel):
    month: str  # 'YYYY-MM'
    categories: list[CategorySpent]
    days: list[DaySpent]
    year: list[MonthSummary]
    expected_cents: int  # still to go out: personal, apart from what already happened
    difference: Difference
    income_by_category: list[IncomeCategory]
    asset_results: list[AssetResult]  # each asset's whole result, all its categories
    pending_expenses: int  # the month's personal expenses still to review
    # The month has no rent dated in it and its due day has passed.
    rent_not_collected: bool
    # Does it match the bank? Apart from what is left to review.
    squared: bool
    statements_until: str | None  # 'YYYY-MM-DD'
    reconciliation: Reconciliation  # the Reconciliation screen's own figures
    balance_equations: list[BalanceEquation]  # every bank account, cards or none
