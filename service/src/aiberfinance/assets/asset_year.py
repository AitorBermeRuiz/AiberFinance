"""An asset's year: its months one by one, the year's total and the monthly average."""

from datetime import date

from aiberfinance.assets.asset_month import NoSuchAsset, collected_and_paid_cents
from aiberfinance.assets.schemas import AssetYear, YearMonth
from aiberfinance.shared.sheets_totals import counted_months
from aiberfinance.store import Store


def read_asset_year(store: Store, asset_id: int, year: int, today: date) -> AssetYear:
    """Each row adds up the same income and expenses as that month's Month view."""
    this_month = today.strftime("%Y-%m")
    sheets = store.asset_sheets_by_month(asset_id)
    months = []
    for n in range(1, 13):
        month = f"{year}-{n:02}"
        if month > this_month:
            break
        collected, paid = collected_and_paid_cents(store, asset_id, month)
        months.append(
            YearMonth(
                month=month,
                collected_cents=collected,
                paid_cents=paid,
                result_cents=collected - paid,
                in_progress=month == this_month,
                sheets=sheets.get(month, False),
            )
        )
    name = store.asset_name(asset_id)
    if name is None:
        raise NoSuchAsset("Ese origen no existe.")
    counted, only_sheets = counted_months(
        year, [m.month for m in months if not m.in_progress], sheets
    )
    over = [m.result_cents for m in months if m.month in counted]
    return AssetYear(
        asset=name,
        year=year,
        years=sorted(
            {y for y in store.asset_years(asset_id) if y <= today.year} | {today.year}
        ),
        months=months,
        only_sheets=only_sheets,
        total_cents=sum(over) + sum(m.result_cents for m in months if m.in_progress),
        average_cents=round(sum(over) / len(over)) if over else None,
    )
