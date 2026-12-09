"""The budget: the categories, and what each expense category has spent in a month."""

from typing import Literal

from pydantic import BaseModel

from aiberfinance.store import Store


class CategorySpent(BaseModel):
    category: str
    spent_cents: int  # positive: money spent


class Budget(BaseModel):
    month: str  # 'YYYY-MM'
    categories: list[CategorySpent]


class Category(BaseModel):
    name: str
    kind: Literal["expense", "income"]
    description: str  # what goes in it, in the owner's words


class Categories(BaseModel):
    categories: list[Category]


def read_categories(store: Store) -> Categories:
    """For the category pickers; editing them comes with the Categories screen."""
    return Categories(
        categories=[Category.model_validate(c) for c in store.categories()]
    )


def read_budget(store: Store, month: str) -> Budget:
    """Pending expenses count under their proposed category: the split holds it."""
    categories = [
        CategorySpent.model_validate(c) for c in store.spent_by_category(month)
    ]
    return Budget(month=month, categories=categories)
