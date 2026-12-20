"""The API's totals: the month's summary and net worth."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import FastAPI, Query

from aiberfinance.shared.bounds import DATED_MONTH
from aiberfinance.store import Store
from aiberfinance.totals.net_worth import read_net_worth
from aiberfinance.totals.schemas import NetWorth, Summary
from aiberfinance.totals.summary import read_summary


def add_totals_routes(app: FastAPI, store: Store, now: Callable[[], datetime]) -> None:
    @app.get("/api/net-worth")
    def get_net_worth() -> NetWorth:
        """Each year's end, or today for this year on the service's clock."""
        return read_net_worth(store, now().date())

    @app.get("/api/summary")
    def get_summary(
        month: Annotated[str | None, Query(pattern=DATED_MONTH)] = None,
    ) -> Summary:
        """month defaults to this month on the service's clock."""
        return read_summary(store, month or now().strftime("%Y-%m"), now().date())
