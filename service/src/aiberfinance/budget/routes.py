"""The API's categories and budget: the month and the year."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import FastAPI, Query

from aiberfinance.budget.budget import read_budget, read_categories
from aiberfinance.budget.budget_year import read_budget_year
from aiberfinance.budget.categories import (
    add_category,
    change_category,
    retire_category,
    set_cap,
)
from aiberfinance.budget.schemas import (
    Budget,
    BudgetYear,
    Categories,
    CategoryPatch,
    NewCap,
    NewCategory,
    Retirement,
)
from aiberfinance.changes.schemas import Change
from aiberfinance.shared.bounds import MONTH, Id
from aiberfinance.store import Store


def add_budget_routes(app: FastAPI, store: Store, now: Callable[[], datetime]) -> None:
    @app.get("/api/categories")
    def get_categories() -> Categories:
        return read_categories(store, now().strftime("%Y-%m"))

    @app.post("/api/categories")
    def new_category(new: NewCategory) -> Change:
        return add_category(store, new, now())

    @app.patch("/api/categories/{category_id}")
    def edit_category(category_id: Id, patch: CategoryPatch) -> Change:
        return change_category(store, category_id, patch, now())

    @app.put("/api/categories/{category_id}/cap")
    def cap_category(category_id: Id, cap: NewCap) -> Change:
        """Valid from that month until changed; setting it again replaces it."""
        return set_cap(store, category_id, cap, now())

    @app.post("/api/categories/{category_id}/retire")
    def retire(category_id: Id, retirement: Retirement) -> Change:
        """Merge the category into another of the same kind and retire it."""
        return retire_category(store, category_id, retirement, now())

    @app.get("/api/budget")
    def get_budget(
        month: Annotated[str | None, Query(pattern=MONTH)] = None,
    ) -> Budget:
        """month defaults to this month on the service's clock."""
        return read_budget(store, month or now().strftime("%Y-%m"))

    @app.get("/api/budget/year")
    def get_budget_year(
        year: Annotated[int | None, Query(ge=1000, le=9999)] = None,
    ) -> BudgetYear:
        """year defaults to this year on the service's clock."""
        moment = now()
        return read_budget_year(store, year or moment.year, moment.date())
