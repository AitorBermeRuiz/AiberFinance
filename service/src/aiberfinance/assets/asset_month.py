"""An asset's month: what came in, what went out, what is still expected, and the result
(ADR 0006: measured by the money that comes in and goes out)."""

from datetime import date

from aiberfinance.assets.schemas import AssetMonth, Collected, Expected, Paid
from aiberfinance.recurring.recurring import read_recurring
from aiberfinance.store import Store

RENT_DUE_DAY = 10  # from this day on, a month with no rent says so


class NoSuchAsset(Exception):
    pass


def rent_is_late(month: str, today: date) -> bool:
    """From the due day of month on."""
    return today.isoformat() >= f"{month}-{RENT_DUE_DAY:02}"


def rent_not_collected(store: Store, asset_id: int, month: str, today: date) -> bool:
    """Its due day has passed and no income of the asset is dated in the month. Only for
    months from the asset's first income on: before it there was no rent to collect."""
    first = store.first_income_month(asset_id)
    return (
        first is not None
        and first < month
        and rent_is_late(month, today)
        and not store.asset_income(asset_id, month)
    )


def collected_and_paid_cents(
    store: Store, asset_id: int, month: str
) -> tuple[int, int]:
    """The month's two sums without what is expected, which is the costly part of the
    whole month."""
    return (
        sum(c["cents"] for c in store.asset_income(asset_id, month)),
        sum(p["cents"] for p in store.asset_expenses(asset_id, month)),
    )


def asset_result_cents(store: Store, asset_id: int, month: str) -> int:
    """Collected minus paid."""
    collected, paid = collected_and_paid_cents(store, asset_id, month)
    return collected - paid


def read_asset_month(
    store: Store, asset_id: int, month: str, today: date
) -> AssetMonth:
    name = store.asset_name(asset_id)
    if name is None:
        raise NoSuchAsset("Ese origen no existe.")
    collected = [
        Collected.model_validate(c) for c in store.asset_income(asset_id, month)
    ]
    paid = [Paid.model_validate(p) for p in store.asset_expenses(asset_id, month)]
    collected_cents = sum(c.cents for c in collected)
    paid_cents = sum(p.cents for p in paid)
    categories = store.asset_category_names(asset_id)
    sheets = store.asset_sheets_by_month(asset_id).get(month, False)
    caps = [
        cap for category, cap in store.caps(month).items() if category in categories
    ]
    flat = read_recurring(store, month)
    flat_payments = [p for p in flat.payments + flat.yearly if p.category in categories]
    expected = [
        Expected(name=p.display_name, day=p.day, cents=p.amount_cents)
        for p in flat_payments
        if p.status == "expected"
    ]
    expected_cents = sum(e.cents for e in expected)
    result = asset_result_cents(store, asset_id, month)
    return AssetMonth(
        asset=name,
        month=month,
        sheets=sheets,
        collected_cents=collected_cents,
        collected=collected,
        paid_cents=paid_cents,
        paid=paid,
        planned_cents=sum(caps) if caps and not sheets else None,
        expected_cents=expected_cents,
        expected=expected,
        result_cents=result,
        result_with_expected_cents=result - expected_cents,
        rent_not_collected=rent_not_collected(store, asset_id, month, today),
    )
