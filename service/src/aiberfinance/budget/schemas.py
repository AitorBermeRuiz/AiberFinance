"""The budget area's request and response models: what its endpoints take and give."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from aiberfinance.shared.bounds import Id, PositiveCents


class CategorySpent(BaseModel):
    category: str
    spent_cents: int  # positive: money spent


class CategoryBudget(CategorySpent):
    description: str
    cap_cents: int | None  # None: no cap row for the month, never 0
    net_to_review_cents: int  # of the pending expenses, part of spent
    pending_count: int
    expected_cents: int  # still to go out: personal recurring payments, never spent
    expected_passes_cap: bool  # spent is within the cap, spent plus expected is not
    # From January to the month, only over those that are Sheets totals or not as it is.
    year_to_date_spent_cents: int
    year_to_date_cap_cents: int  # the sum of the caps of those months


class PersonalBlock(BaseModel):
    spent_cents: int
    budget_cents: int  # the sum of the caps of the categories listed
    net_to_review_cents: int
    expected_cents: int
    total_with_expected_cents: int  # spent plus expected
    # Budget less the total with expected; None when not above 0.
    surplus_cents: int | None
    # By how much expected takes the total past a budget spent alone is within.
    expected_overage_cents: int | None
    squared: bool  # every bank account and credit card squared for the month


class Budget(BaseModel):
    month: str  # 'YYYY-MM'
    sheets: bool  # from the old spreadsheet: no cap, never squared
    categories: list[CategoryBudget]
    personal: PersonalBlock


class Category(BaseModel):
    id: int
    name: str
    kind: Literal["expense", "income"]
    description: str  # what goes in it, in the owner's words
    # Otros, Otros ingresos and what points to an asset (Piso): never retired, merged or
    # renamed.
    fixed: bool
    # A category merges only into one that has an asset and counts in the totals the same way.
    has_asset: bool
    counts_in_totals: bool
    cap_cents: int | None  # this month's; None for income, and when there is none


class Categories(BaseModel):
    categories: list[Category]


class BudgetYearMonth(BaseModel):
    month: str  # 'YYYY-MM'
    expenses_cents: int
    income_cents: int
    in_progress: bool  # carries `*`, left out of every figure and comparison
    sheets: (
        bool  # carries `†`: from the old spreadsheet, never added up with the system's
    )
    # Income less expenses of the months counted up to this one; None when it is left out.
    cumulative_difference_cents: int | None


class Figures(BaseModel):
    expenses_cents: int
    income_cents: int
    difference_cents: int  # income less expenses, never called savings
    difference_percent: int | None  # of income; None when there is no income


class PeriodFigures(Figures):
    year: int


class MostSpentMonth(BaseModel):
    month: str
    expenses_cents: int


class CategoryMonth(BaseModel):
    month: str
    spent_cents: int
    cap_cents: int | None  # None: no cap in force, never 0


class CapChange(BaseModel):
    from_month: str  # 'YYYY-MM' the amount started in
    amount_cents: int
    previous_cents: int | None  # the amount it replaced; None for the first


class CategoryYear(BaseModel):
    category: str
    retired: bool  # merged into another: shown in the months it had spending or a cap
    months: list[CategoryMonth]  # as many as the year's months
    cap_changes: list[CapChange]  # all of them, not only the year's


class ClosedYear(PeriodFigures):
    leaves_out_sheets: (
        bool  # some of its months are Sheets totals, in none of its figures
    )
    categories: list[CategorySpent]  # every category, as the table's rows


class BudgetYear(BaseModel):
    year: int
    years: list[int]  # with movements, and this one always
    has_data: bool  # false: the screen says «sin datos», never zero
    months: list[BudgetYearMonth]  # up to the month in progress: none ahead
    only_sheets: bool  # nothing but Sheets months: the figures are theirs
    # Of the complete months, without the Sheets ones unless only_sheets; None while there
    # is none.
    figures: Figures | None
    most_spent_month: MostSpentMonth | None
    # Over the same months; None too when one of them is a Sheets month and this year's are
    # the system's, or the other way round.
    previous_year: PeriodFigures | None
    categories: list[CategoryYear]
    # The last five with movements of the system, oldest first.
    closed_years: list[ClosedYear]
    closed_sheets_years: list[int]  # nothing but Sheets months: not compared
    average_closed_expenses_cents: int | None  # of those that leave no month out


Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


# 'YYYY-MM', the year from 1000: a MONTH with days to it.
FromMonth = Annotated[str, Field(pattern=r"^[1-9]\d{3}-(0[1-9]|1[0-2])$")]


class NewCategory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Text
    kind: Literal["expense", "income"]
    description: Text  # what the AI reads to classify, and the owner on hover
    cap_cents: PositiveCents | None = None  # an expense category's, from this month
    # False: what is in it counts in no expense, income, budget or asset figure, only
    # in balances (a deposit that passes through the bank).
    counts_in_totals: bool = True


class CategoryPatch(BaseModel):
    """What changes; what it leaves out stays."""

    model_config = ConfigDict(extra="forbid")

    name: Text | None = None
    description: Text | None = None


class NewCap(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount_cents: PositiveCents
    from_month: FromMonth


class Retirement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    merge_into: (
        Id  # another category of the same kind, which takes its splits and rules
    )
