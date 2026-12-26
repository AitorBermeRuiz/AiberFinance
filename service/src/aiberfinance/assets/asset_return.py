"""The flat's return: its result over the last twelve complete calendar months, over the
capital the owner put in. Computed on each read, never stored (ADR 0006)."""

from datetime import date

from aiberfinance.assets.asset_month import NoSuchAsset, asset_result_cents
from aiberfinance.assets.schemas import AssetReturn
from aiberfinance.statements.reconciliation import is_squared, read_reconciliation
from aiberfinance.store import Store

MONTHS = 12


def _previous_months(today: date) -> list[str]:
    year, number = today.year, today.month
    months = []
    for _ in range(MONTHS):
        year, number = (year, number - 1) if number > 1 else (year - 1, 12)
        months.append(f"{year:04}-{number:02}")
    return months[::-1]


def _data_starts(store: Store, asset_id: int) -> str:
    """The first day ('YYYY-MM-DD') the flat's data covers whole: the latest start date
    among the bank accounts that hold its movements (all of them while it has none).
    After every day when no account starts: nothing is covered."""
    # shortcut: no historical load yet, until milestone 6's history load sets its first month.
    holding = store.asset_account_ids(asset_id)
    accounts = [a for a in store.bank_accounts() if a["id"] in holding] or (
        store.bank_accounts()
    )
    return max((str(a["start_date"]) for a in accounts), default="9999-12-31")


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
    result = sum(asset_result_cents(store, asset_id, m) for m in months)
    return AssetReturn(
        months=months,
        months_missing=0,
        capital_cents=capital,
        result_cents=result,
        percent=round(result * 100 / capital, 2) if capital else None,
        not_squared=[
            r.month
            for r in (read_reconciliation(store, m) for m in months)
            if not r.sheets and not is_squared(r)
        ],
    )
