"""The Budget's Year view: spending per category and month with each month's cap beside
it, how each cap changed, and the years to compare. Also the annual Summary's figures."""

from datetime import date

from aiberfinance.budget.schemas import (
    BudgetYear,
    BudgetYearMonth,
    CapChange,
    CategoryMonth,
    CategorySpent,
    CategoryYear,
    ClosedYear,
    Figures,
    MostSpentMonth,
    PeriodFigures,
)
from aiberfinance.shared.sheets_totals import counted_months
from aiberfinance.store import Store

FIVE = 5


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
    sheets = store.sheets_by_month()
    with_movements = {y for m in sheets if (y := int(m[:4])) <= today.year}
    years = sorted(with_movements | {today.year})
    totals = {m: store.month_totals(m) for m in _months(year, this_month)}
    counted, only_sheets = counted_months(
        year, [m for m in totals if m != this_month], sheets
    )
    running = 0
    months = []
    for month, (expenses, income) in totals.items():
        in_progress = month == this_month
        left_out = in_progress or (sheets.get(month, False) and not only_sheets)
        running += 0 if left_out else income - expenses
        months.append(
            BudgetYearMonth(
                month=month,
                expenses_cents=expenses,
                income_cents=income,
                in_progress=in_progress,
                sheets=sheets.get(month, False),
                cumulative_difference_cents=None if left_out else running,
            )
        )
    previous = year - 1
    previous_counted = [f"{previous}-{m[5:]}" for m in counted]
    comparable = all(
        sheets.get(m, only_sheets) == only_sheets for m in previous_counted
    )
    previous_totals = [store.month_totals(m) for m in previous_counted]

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

    counted_by_year = {
        y: counted_months(y, _months(y, "9999"), sheets)
        for y in years
        if y < today.year
    }
    closed = []
    for closed_year, year_months in [
        (y, months) for y, (months, only) in counted_by_year.items() if not only
    ][-FIVE:]:
        month_figures = [store.month_totals(m) for m in year_months]
        closed.append(
            ClosedYear(
                year=closed_year,
                **_figures(
                    sum(e for e, _ in month_figures), sum(i for _, i in month_figures)
                ).model_dump(),
                leaves_out_sheets=len(year_months) < 12,
                categories=[
                    CategorySpent(
                        category=name,
                        spent_cents=sum(spent.get((name, m), 0) for m in year_months),
                    )
                    for name, _ in names
                ],
            )
        )
    whole = [c.expenses_cents for c in closed if not c.leaves_out_sheets]
    most_spent = max(
        (m for m in months if m.month in counted),
        key=lambda m: m.expenses_cents,
        default=None,
    )
    return BudgetYear(
        year=year,
        years=years,
        has_data=year in with_movements,
        months=months,
        only_sheets=only_sheets,
        figures=_figures(
            sum(totals[m][0] for m in counted), sum(totals[m][1] for m in counted)
        )
        if counted and year in with_movements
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
        if counted and comparable and previous in with_movements
        else None,
        categories=categories,
        closed_years=closed,
        closed_sheets_years=[y for y, (_, only) in counted_by_year.items() if only],
        average_closed_expenses_cents=round(sum(whole) / len(whole)) if whole else None,
    )
