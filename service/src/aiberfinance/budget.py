"""The budget: what each expense category has spent in a month."""

from pydantic import BaseModel

from aiberfinance.store import Store


class CategorySpent(BaseModel):
    category: str
    spent_cents: int  # positive: money spent


class Budget(BaseModel):
    month: str  # 'YYYY-MM'
    categories: list[CategorySpent]


def read_budget(store: Store, month: str) -> Budget:
    """Pending expenses count under their proposed category: the split holds it."""
    categories = [
        CategorySpent.model_validate(c) for c in store.spent_by_category(month)
    ]
    return Budget(month=month, categories=categories)
