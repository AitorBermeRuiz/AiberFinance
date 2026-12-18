"""The Summary: a month's spending by category and by day, and its year month by month."""

from datetime import date, timedelta

from pydantic import BaseModel

from aiberfinance.budget import CategorySpent, expected_by_category
from aiberfinance.reconciliation import (
    BalanceEquation,
    Reconciliation,
    bank_balances,
    is_squared,
    read_reconciliation,
    statements_until,
)
from aiberfinance.store import Store


class DaySpent(BaseModel):
    date: str  # 'YYYY-MM-DD'
    spent_cents: int  # from the 1st of the month to this day, included


class MonthSummary(BaseModel):
    month: str  # 'YYYY-MM'
    expenses_cents: int
    income_cents: int
    partial: bool  # the month in progress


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
    pending_expenses: int  # the month's personal expenses still to review
    # Does it match the bank? Apart from what is left to review.
    squared: bool
    statements_until: str | None  # 'YYYY-MM-DD'
    reconciliation: Reconciliation  # the Reconciliation screen's own figures
    balance_equations: list[BalanceEquation]  # every bank account, cards or none


# shortcut: the rent category is not stored apart, so an asset that only paid this month
# is listed under the built-in name; when the owner can rename it, store it.
RENT_CATEGORY = "Rentas"


def income_by_category(store: Store, month: str) -> tuple[list[IncomeCategory], int]:
    """The month's income by category, rent opened by asset as its result (collected
    minus paid), and the assets' results added up. Rent put in the rent category with no
    asset joins its one line."""
    results: dict[str, int] = {
        a: -paid for a, paid in store.paid_by_asset(month).items()
    }
    lines: dict[str, IncomeCategory] = {}
    rent_category = RENT_CATEGORY
    for category, asset, cents in store.income_by_category(month):
        if asset is None:
            line = lines.setdefault(
                category, IncomeCategory(category=category, cents=0, assets=[])
            )
            line.cents += cents
        else:
            rent_category = category
            results[asset] = results.get(asset, 0) + cents
    if results:
        rent = lines.setdefault(
            rent_category, IncomeCategory(category=rent_category, cents=0, assets=[])
        )
        rent.assets = [
            AssetResult(asset=a, cents=c) for a, c in sorted(results.items())
        ]
        rent.cents += sum(results.values())
    return sorted(lines.values(), key=lambda c: c.category), sum(results.values())


def read_summary(store: Store, month: str, today: date) -> Summary:
    """Days up to today in the month in progress, and the year up to it: none ahead."""
    this_month = today.strftime("%Y-%m")
    spent = store.spent_by_day(month)
    days: list[DaySpent] = []
    day, total = date.fromisoformat(f"{month}-01"), 0
    while day.strftime("%Y-%m") == month and day <= today:
        total += spent.get(day.isoformat(), 0)
        days.append(DaySpent(date=day.isoformat(), spent_cents=total))
        day += timedelta(days=1)
    year = []
    for m in (f"{month[:4]}-{n:02}" for n in range(1, 13)):
        if m > this_month:
            break
        expenses, income = store.month_totals(m)
        year.append(
            MonthSummary(
                month=m,
                expenses_cents=expenses,
                income_cents=income,
                partial=m == this_month,
            )
        )
    categories = [
        CategorySpent.model_validate(c) for c in store.spent_by_category(month)
    ]
    reconciliation = read_reconciliation(store, month)
    income_lines, flat = income_by_category(store, month)
    expenses, income = store.month_totals(month)
    return Summary(
        month=month,
        categories=categories,
        days=days,
        year=year,
        expected_cents=sum(expected_by_category(store, month).values()),
        difference=Difference(
            personal_cents=income - flat - expenses,
            flat_cents=flat,
            total_cents=income - expenses,
        ),
        income_by_category=income_lines,
        pending_expenses=store.pending_expense_count(month),
        squared=is_squared(reconciliation),
        statements_until=statements_until(store),
        reconciliation=reconciliation,
        balance_equations=bank_balances(store),
    )
