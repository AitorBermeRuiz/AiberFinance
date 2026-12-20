"""The API's assets: the owner's flat, its month and year, and the figures he writes."""

from collections.abc import Callable
from datetime import date, datetime
from typing import Annotated

from fastapi import FastAPI, Query

from aiberfinance.assets.asset_figures import write_figures, write_loan_balance
from aiberfinance.assets.asset_month import read_asset_month
from aiberfinance.assets.asset_return import read_asset_return
from aiberfinance.assets.asset_year import read_asset_year
from aiberfinance.assets.assets import add_asset, read_assets
from aiberfinance.assets.schemas import (
    Asset,
    AssetFigures,
    AssetMonth,
    AssetReturn,
    Assets,
    AssetYear,
    LoanBalanceToWrite,
    NewAsset,
)
from aiberfinance.changes.schemas import Change
from aiberfinance.shared.bounds import DATED_MONTH, Id
from aiberfinance.store import Store


def add_asset_routes(app: FastAPI, store: Store, now: Callable[[], datetime]) -> None:
    @app.get("/api/assets")
    def get_assets() -> Assets:
        return read_assets(store)

    @app.post("/api/assets")
    def post_asset(new: NewAsset) -> Asset:
        return add_asset(store, new)

    @app.patch("/api/assets/{asset_id}")
    def patch_asset(asset_id: Id, figures: AssetFigures) -> Change:
        """The owner's capital and deposit held: written by hand, in no total."""
        return write_figures(store, asset_id, figures, now())

    @app.put("/api/assets/{asset_id}/loan-balances/{day}")
    def put_loan_balance(
        asset_id: Id, day: date, written: LoanBalanceToWrite
    ) -> Change:
        """The loan balance on a day, replacing the one that day has."""
        return write_loan_balance(store, asset_id, day, written, now())

    @app.get("/api/assets/{asset_id}/month")
    def get_asset_month(
        asset_id: Id, month: Annotated[str | None, Query(pattern=DATED_MONTH)] = None
    ) -> AssetMonth:
        """month defaults to this month on the service's clock."""
        return read_asset_month(
            store, asset_id, month or now().strftime("%Y-%m"), now().date()
        )

    @app.get("/api/assets/{asset_id}/return")
    def get_asset_return(asset_id: Id) -> AssetReturn:
        """The last twelve complete months' result over the capital, on the service's clock."""
        return read_asset_return(store, asset_id, now().date())

    @app.get("/api/assets/{asset_id}/year")
    def get_asset_year(
        asset_id: Id, year: Annotated[int | None, Query(ge=1000, le=9999)] = None
    ) -> AssetYear:
        """year defaults to this year on the service's clock."""
        return read_asset_year(store, asset_id, year or now().year, now().date())
