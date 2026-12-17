"""The Summary: a month's spending by category and by day, and its year month by month."""

from datetime import date, timedelta

from pydantic import BaseModel

from aiberfinance.budget import CategorySpent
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


class Summary(BaseModel):
    month: str  # 'YYYY-MM'
    categories: list[CategorySpent]
    days: list[DaySpent]
    year: list[MonthSummary]
    # Does it match the bank? Apart from what is left to review.
    squared: bool
    statements_until: str | None  # 'YYYY-MM-DD'
    reconciliation: Reconciliation  # the Reconciliation screen's own figures
    balance_equations: list[BalanceEquation]  # every bank account, cards or none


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
    return Summary(
        month=month,
        categories=categories,
        days=days,
        year=year,
        squared=is_squared(reconciliation),
        statements_until=statements_until(store),
        reconciliation=reconciliation,
        balance_equations=bank_balances(store),
    )
