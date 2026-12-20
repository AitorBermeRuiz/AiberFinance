"""An asset's year: its months one by one, the year's total and the monthly average."""

from datetime import date

from pydantic import BaseModel

from aiberfinance.assets.asset_month import NoSuchAsset, read_asset_month
from aiberfinance.store import Store


class YearMonth(BaseModel):
    month: str  # 'YYYY-MM'
    collected_cents: int
    paid_cents: int
    result_cents: int
    in_progress: bool  # carries `*`, left out of the average


class AssetYear(BaseModel):
    asset: str
    year: int
    years: list[int]  # up to this one, which is always there, and those with movements
    months: list[YearMonth]  # up to the month in progress: none ahead
    total_cents: int  # of every row shown, the month in progress included
    average_cents: int | None  # of the months over; None while there is none


def read_asset_year(store: Store, asset_id: int, year: int, today: date) -> AssetYear:
    """Each row is that month's Month view, so the two never disagree."""
    this_month = today.strftime("%Y-%m")
    months = []
    for n in range(1, 13):
        month = f"{year}-{n:02}"
        if month > this_month:
            break
        read = read_asset_month(store, asset_id, month, today)
        months.append(
            YearMonth(
                month=month,
                collected_cents=read.collected_cents,
                paid_cents=read.paid_cents,
                result_cents=read.result_cents,
                in_progress=month == this_month,
            )
        )
    name = store.asset_name(asset_id)
    if name is None:
        raise NoSuchAsset("Ese origen no existe.")
    over = [m.result_cents for m in months if not m.in_progress]
    return AssetYear(
        asset=name,
        year=year,
        years=sorted(
            {y for y in store.asset_years(asset_id) if y <= today.year} | {today.year}
        ),
        months=months,
        total_cents=sum(m.result_cents for m in months),
        average_cents=round(sum(over) / len(over)) if over else None,
    )
