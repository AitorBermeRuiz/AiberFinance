"""The flat's return: its result over the last twelve complete calendar months, over the
capital the owner put in. Computed on each read, never stored (ADR 0006)."""

from datetime import date

from pydantic import BaseModel

from aiberfinance.asset_month import NoSuchAsset, read_asset_month
from aiberfinance.reconciliation import is_squared, read_reconciliation
from aiberfinance.store import Store

MONTHS = 12


class AssetReturn(BaseModel):
    months: list[str]  # the twelve last calendar months that have ended, oldest first
    months_missing: int  # of them, those the system has no data for the whole of
    capital_cents: int | None  # what the owner wrote; None until he does
    result_cents: int | None  # over the twelve months; None while any is missing
    percent: float | None  # None while a month is missing or there is no capital
    not_squared: list[
        str
    ]  # of the twelve, those not squared; empty while any is missing


def _previous_months(today: date) -> list[str]:
    year, number = today.year, today.month
    months = []
    for _ in range(MONTHS):
        year, number = (year, number - 1) if number > 1 else (year - 1, 12)
        months.append(f"{year:04}-{number:02}")
    return months[::-1]


def _data_starts(store: Store, asset_id: int) -> str:
    """The first day ('YYYY-MM-DD') the flat's data covers whole: the earliest bank
    account's start date, or the first day of the month of a movement of the flat
    loaded from before it. After every day when no account starts: nothing is covered."""
    starts = [a["start_date"] for a in store.bank_accounts()]
    if not starts:
        return "9999-12-31"
    start = min(str(s) for s in starts)
    loaded = store.first_asset_month(asset_id)
    return f"{loaded}-01" if loaded is not None and f"{loaded}-01" < start else start


def read_asset_return(store: Store, asset_id: int, today: date) -> AssetReturn:
    """A month counts once it has ended and begins on or after the day the data starts."""
    asset = next((a for a in store.assets() if a["id"] == asset_id), None)
    if asset is None:
        raise NoSuchAsset("Ese origen no existe.")
    months = _previous_months(today)
    starts = _data_starts(store, asset_id)
    complete = [m for m in months if f"{m}-01" >= starts]
    missing = MONTHS - len(complete)
    capital = asset["capital_cents"]
    if missing:
        return AssetReturn(
            months=months,
            months_missing=missing,
            capital_cents=capital,
            result_cents=None,
            percent=None,
            not_squared=[],
        )
    result = sum(
        read_asset_month(store, asset_id, m, today).result_cents for m in months
    )
    return AssetReturn(
        months=months,
        months_missing=0,
        capital_cents=capital,
        result_cents=result,
        percent=round(result * 100 / capital, 2) if capital else None,
        not_squared=[
            m for m in months if not is_squared(read_reconciliation(store, m))
        ],
    )
