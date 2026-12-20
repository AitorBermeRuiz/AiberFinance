"""The Budget's Year view: spending per category and month with each month's cap beside
it, how each cap changed, and the years to compare. Also the annual Summary's figures."""

from datetime import date

from pydantic import BaseModel

from aiberfinance.budget.budget import CategorySpent
from aiberfinance.store import Store

FIVE = 5


class BudgetYearMonth(BaseModel):
    month: str  # 'YYYY-MM'
    expenses_cents: int
    income_cents: int
    in_progress: bool  # carries `*`, left out of every figure and comparison
    # Income less expenses of the complete months up to this one; None in progress.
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
    categories: list[CategorySpent]  # every category, as the table's rows


class BudgetYear(BaseModel):
    year: int
    years: list[int]  # with movements, and this one always
    has_data: bool  # false: the screen says «sin datos», never zero
    months: list[BudgetYearMonth]  # up to the month in progress: none ahead
    figures: Figures | None  # of the complete months; None while there is none
    most_spent_month: MostSpentMonth | None
    previous_year: PeriodFigures | None  # over the same complete months
    categories: list[CategoryYear]
    closed_years: list[ClosedYear]  # the last five with movements, oldest first
    average_closed_expenses_cents: int | None


def _figures(expenses: int, income: int) -> Figures:
    difference = income - expenses
    return Figures(
        expenses_cents=expenses,
        income_cents=income,
        difference_cents=difference,
        difference_percent=round(difference * 100 / income) if income > 0 else None,
    )


def _months(year: int, up_to: str) -> list[str]:
    return [m for m in (f"{year}-{n:02}" for n in range(1, 13)) if m <= up_to]


def read_budget_year(store: Store, year: int, today: date) -> BudgetYear:
    this_month = today.strftime("%Y-%m")
    with_movements = {y for y in store.movement_years() if y <= today.year}
    years = sorted(with_movements | {today.year})
    totals = {m: store.month_totals(m) for m in _months(year, this_month)}
    complete = [m for m in totals if m != this_month]
    running = 0
    months = []
    for month, (expenses, income) in totals.items():
        in_progress = month == this_month
        running += 0 if in_progress else income - expenses
        months.append(
            BudgetYearMonth(
                month=month,
                expenses_cents=expenses,
                income_cents=income,
                in_progress=in_progress,
                cumulative_difference_cents=None if in_progress else running,
            )
        )
    previous = year - 1
    previous_complete = [f"{previous}-{m[5:]}" for m in complete]
    previous_totals = [store.month_totals(m) for m in previous_complete]

    spent = store.spent_by_category_and_month(f"{min(years)}-01", f"{today.year}-12")
    caps = {m: store.caps(m) for m in totals}
    history = store.cap_history()
    names = store.personal_expense_categories()
    categories = []
    for name, retired in names:
        rows = [
            CategoryMonth(
                month=m,
                spent_cents=spent.get((name, m), 0),
                cap_cents=caps[m].get(name),
            )
            for m in totals
        ]
        if any(r.spent_cents or r.cap_cents is not None for r in rows):
            amounts = history.get(name, [])
            categories.append(
                CategoryYear(
                    category=name,
                    retired=retired,
                    months=rows,
                    cap_changes=[
                        CapChange(
                            from_month=from_month,
                            amount_cents=cents,
                            previous_cents=amounts[i - 1][1] if i else None,
                        )
                        for i, (from_month, cents) in enumerate(amounts)
                    ],
                )
            )

    closed = []
    for closed_year in [y for y in years if y < today.year][-FIVE:]:
        year_months = _months(closed_year, "9999")
        month_figures = [store.month_totals(m) for m in year_months]
        closed.append(
            ClosedYear(
                year=closed_year,
                **_figures(
                    sum(e for e, _ in month_figures), sum(i for _, i in month_figures)
                ).model_dump(),
                categories=[
                    CategorySpent(
                        category=name,
                        spent_cents=sum(spent.get((name, m), 0) for m in year_months),
                    )
                    for name, _ in names
                ],
            )
        )
    most_spent = max(
        (m for m in months if not m.in_progress),
        key=lambda m: m.expenses_cents,
        default=None,
    )
    return BudgetYear(
        year=year,
        years=years,
        has_data=year in with_movements,
        months=months,
        figures=_figures(
            sum(totals[m][0] for m in complete), sum(totals[m][1] for m in complete)
        )
        if complete and year in with_movements
        else None,
        most_spent_month=MostSpentMonth(
            month=most_spent.month, expenses_cents=most_spent.expenses_cents
        )
        if most_spent and year in with_movements and most_spent.expenses_cents
        else None,
        previous_year=PeriodFigures(
            year=previous,
            **_figures(
                sum(e for e, _ in previous_totals), sum(i for _, i in previous_totals)
            ).model_dump(),
        )
        if complete and previous in with_movements
        else None,
        categories=categories,
        closed_years=closed,
        average_closed_expenses_cents=round(
            sum(c.expenses_cents for c in closed) / len(closed)
        )
        if closed
        else None,
    )
