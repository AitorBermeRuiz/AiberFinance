"""The Summary: a month's spending by category and by day, and its year month by month."""

from datetime import date, timedelta

from pydantic import BaseModel

from aiberfinance.assets.asset_month import rent_not_collected
from aiberfinance.budget.budget import expected_by_category
from aiberfinance.budget.schemas import CategorySpent
from aiberfinance.statements.reconciliation import (
    bank_balances,
    is_squared,
    read_reconciliation,
    statements_until,
)
from aiberfinance.statements.schemas import BalanceEquation, Reconciliation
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
    asset_results: list[AssetResult]  # each asset's whole result, all its categories
    pending_expenses: int  # the month's personal expenses still to review
    # The month has no rent dated in it and its due day has passed.
    rent_not_collected: bool
    # Does it match the bank? Apart from what is left to review.
    squared: bool
    statements_until: str | None  # 'YYYY-MM-DD'
    reconciliation: Reconciliation  # the Reconciliation screen's own figures
    balance_equations: list[BalanceEquation]  # every bank account, cards or none


def income_by_category(
    store: Store, month: str
) -> tuple[list[IncomeCategory], list[AssetResult]]:
    """The month's income by category, rent opened by asset as its result, and the assets'
    results added up. An asset's rent keeps each category it came in; what the asset
    paid is taken off once, from the category it collected most in (the first by name on
    a tie), or, with no rent that month, from its own rent category (found by identity,
    so a rename or a merge follows; an asset with none yet stands for itself)."""
    lines: dict[str, IncomeCategory] = {}

    def line(category: str) -> IncomeCategory:
        return lines.setdefault(
            category, IncomeCategory(category=category, cents=0, assets=[])
        )

    collected: dict[str, dict[str, int]] = {}  # asset -> category -> cents
    for category, asset, cents in store.income_by_category(month):
        if asset is None:
            line(category).cents += cents
        else:
            collected.setdefault(asset, {})[category] = cents
    paid = store.paid_by_asset(month)
    homes = store.rent_category_by_asset()
    results: list[AssetResult] = []
    for asset in sorted(collected.keys() | paid.keys()):
        by_category = dict(collected.get(asset, {}))
        if by_category:
            home = min(by_category, key=lambda c: (-by_category[c], c))
        else:
            home = homes.get(asset, asset)
            by_category[home] = 0
        by_category[home] -= paid.get(asset, 0)
        for category, cents in by_category.items():
            row = line(category)
            row.cents += cents
            row.assets.append(AssetResult(asset=asset, cents=cents))
        results.append(AssetResult(asset=asset, cents=sum(by_category.values())))
    return sorted(lines.values(), key=lambda c: c.category), results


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
    income_lines, asset_results = income_by_category(store, month)
    flat = sum(r.cents for r in asset_results)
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
        asset_results=asset_results,
        pending_expenses=store.pending_expense_count(month),
        rent_not_collected=any(
            rent_not_collected(store, asset["id"], month, today)
            for asset in store.assets()
            if asset["fixed"]
        ),
        squared=is_squared(reconciliation),
        statements_until=statements_until(store),
        reconciliation=reconciliation,
        balance_equations=bank_balances(store),
    )
