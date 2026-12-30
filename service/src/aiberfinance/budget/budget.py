"""The budget: the categories, and what each expense category has spent in a month."""

from aiberfinance.budget.schemas import (
    Budget,
    Categories,
    Category,
    CategoryBudget,
    PersonalBlock,
)
from aiberfinance.recurring.recurring import read_recurring
from aiberfinance.recurring.schemas import RecurringPayment
from aiberfinance.statements.reconciliation import is_squared, read_reconciliation
from aiberfinance.store import Store


def read_categories(store: Store, month: str) -> Categories:
    """The categories not retired, with the cap each has in this month ('YYYY-MM')."""
    caps = store.caps(month)
    return Categories(
        categories=[
            Category(
                id=c["id"],
                name=c["name"],
                kind=c["kind"],
                description=c["description"],
                fixed=bool(c["fixed"]),
                has_asset=bool(c["has_asset"]),
                counts_in_totals=bool(c["counts_in_totals"]),
                cap_cents=caps.get(c["name"]),
            )
            for c in store.categories()
        ]
    )


def expected_payments(store: Store, month: str) -> list[RecurringPayment]:
    """The payments the surplus takes off as still to go out this month: neither the flat's
    nor those of a category that counts in no total."""
    counted = {c["name"] for c in store.categories() if c["counts_in_totals"]}
    recurring = read_recurring(store, month)
    return [
        p
        for p in recurring.payments + recurring.yearly
        if p.status == "expected" and not p.flat and p.category in counted
    ]


def expected_by_category(store: Store, month: str) -> dict[str, int]:
    """What is still to go out this month per personal category: the flat's apart."""
    expected: dict[str, int] = {}
    for p in expected_payments(store, month):
        expected[p.category] = expected.get(p.category, 0) + p.amount_cents
    return expected


def read_budget(store: Store, month: str) -> Budget:
    """Pending expenses count under their proposed category: the split holds it."""
    year = month[:4]
    sheets_by_month = store.sheets_by_month()
    sheets = sheets_by_month.get(month, False)
    caps = store.caps(month)
    review = store.to_review(month)
    descriptions = {c["name"]: c["description"] for c in store.categories()}
    year_to_date = [
        m
        for m in (f"{year}-{n:02}" for n in range(1, int(month[5:]) + 1))
        if sheets_by_month.get(m, False) == sheets
    ]
    year_spent = store.spent_by_category_and_month(f"{year}-01", month)
    year_caps = [store.caps(m) for m in year_to_date]
    expected = expected_by_category(store, month)
    categories = [
        CategoryBudget(
            category=c["category"],
            spent_cents=c["spent_cents"],
            description=descriptions.get(c["category"], ""),
            cap_cents=caps.get(c["category"]),
            # A refund of the category may pay back what is still to review.
            net_to_review_cents=min(
                review.get(c["category"], (0, 0))[0], c["spent_cents"]
            ),
            expected_cents=expected.get(c["category"], 0),
            expected_passes_cap=(cap := caps.get(c["category"])) is not None
            and c["spent_cents"]
            <= cap
            < c["spent_cents"] + expected.get(c["category"], 0),
            pending_count=review.get(c["category"], (0, 0))[1],
            year_to_date_spent_cents=sum(
                year_spent.get((c["category"], m), 0) for m in year_to_date
            ),
            year_to_date_cap_cents=sum(m.get(c["category"], 0) for m in year_caps),
        )
        for c in store.spent_by_category(month)
    ]
    reconciliation = read_reconciliation(store, month)
    spent = sum(c.spent_cents for c in categories)
    budgeted = sum(c.cap_cents or 0 for c in categories)
    total_expected = sum(c.expected_cents for c in categories)
    surplus = budgeted - spent - total_expected
    return Budget(
        month=month,
        sheets=sheets,
        categories=categories,
        personal=PersonalBlock(
            spent_cents=spent,
            budget_cents=budgeted,
            net_to_review_cents=sum(c.net_to_review_cents for c in categories),
            expected_cents=total_expected,
            total_with_expected_cents=spent + total_expected,
            surplus_cents=surplus if surplus > 0 else None,
            expected_overage_cents=-surplus
            if spent <= budgeted and surplus < 0
            else None,
            squared=is_squared(reconciliation),
        ),
    )
