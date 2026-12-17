"""The budget: the categories, and what each expense category has spent in a month."""

from typing import Literal

from pydantic import BaseModel

from aiberfinance.reconciliation import read_reconciliation
from aiberfinance.store import Store


class CategorySpent(BaseModel):
    category: str
    spent_cents: int  # positive: money spent


class CategoryBudget(CategorySpent):
    description: str
    cap_cents: int | None  # None: no cap row for the month, never 0
    net_to_review_cents: int  # of the pending expenses, part of spent
    pending_count: int
    year_to_date_spent_cents: int  # from January to the month
    year_to_date_cap_cents: int  # the sum of the caps of those months


class PersonalBlock(BaseModel):
    spent_cents: int
    budget_cents: int  # the sum of the caps of the categories listed
    net_to_review_cents: int
    squared: bool  # every bank account and credit card squared for the month


class Budget(BaseModel):
    month: str  # 'YYYY-MM'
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


def read_budget(store: Store, month: str) -> Budget:
    """Pending expenses count under their proposed category: the split holds it."""
    year = month[:4]
    caps = store.caps(month)
    review = store.to_review(month)
    descriptions = {c["name"]: c["description"] for c in store.categories()}
    year_spent = {
        c["category"]: c["spent_cents"]
        for c in store.spent_by_category(month, since=f"{year}-01")
    }
    year_caps = [store.caps(f"{year}-{n:02}") for n in range(1, int(month[5:]) + 1)]
    categories = [
        CategoryBudget(
            category=c["category"],
            spent_cents=c["spent_cents"],
            description=descriptions.get(c["category"], ""),
            cap_cents=caps.get(c["category"]),
            net_to_review_cents=review.get(c["category"], (0, 0))[0],
            pending_count=review.get(c["category"], (0, 0))[1],
            year_to_date_spent_cents=year_spent[c["category"]],
            year_to_date_cap_cents=sum(m.get(c["category"], 0) for m in year_caps),
        )
        for c in store.spent_by_category(month)
    ]
    reconciliation = read_reconciliation(store, month)
    return Budget(
        month=month,
        categories=categories,
        personal=PersonalBlock(
            spent_cents=sum(c.spent_cents for c in categories),
            budget_cents=sum(c.cap_cents or 0 for c in categories),
            net_to_review_cents=sum(c.net_to_review_cents for c in categories),
            # No account or card at all is nothing squared, not a squared nothing.
            squared=bool(reconciliation.accounts or reconciliation.cards)
            and all(a.squared for a in reconciliation.accounts)
            and all(c.squared for c in reconciliation.cards),
        ),
    )
