"""An asset's month: what came in, what went out, what is still expected, and the result
(ADR 0006: measured by the money that comes in and goes out)."""

from datetime import date

from pydantic import BaseModel

from aiberfinance.recurring.recurring import read_recurring
from aiberfinance.store import Store

RENT_DUE_DAY = 10  # from this day on, a month with no rent says so


class NoSuchAsset(Exception):
    pass


class Collected(BaseModel):
    date: str  # 'YYYY-MM-DD'
    category: str
    cents: int


class Paid(BaseModel):
    date: str  # 'YYYY-MM-DD'
    name: str
    cents: int  # what it cost once its refunds are taken off
    cost_cents: int  # before them
    refunded_cents: int
    yearly: bool  # a yearly payment: noted beside paid so an odd month explains itself


class Expected(BaseModel):
    name: str
    day: int
    cents: int


class AssetMonth(BaseModel):
    asset: str
    month: str  # 'YYYY-MM'
    collected_cents: int
    collected: list[Collected]
    paid_cents: int  # net of refunds, whenever they arrive
    paid: list[Paid]
    planned_cents: int | None  # the cap of its categories; None when none has one
    expected_cents: int  # still to go out: listed under paid, never added to it
    expected: list[Expected]
    result_cents: int  # collected minus paid, below zero too
    result_with_expected_cents: int
    rent_not_collected: bool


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


def asset_result_cents(store: Store, asset_id: int, month: str) -> int:
    """Collected minus paid: the month's result without what is expected, which is the
    costly part of the whole month."""
    collected: int = sum(c["cents"] for c in store.asset_income(asset_id, month))
    paid: int = sum(p["cents"] for p in store.asset_expenses(asset_id, month))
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
        collected_cents=collected_cents,
        collected=collected,
        paid_cents=paid_cents,
        paid=paid,
        planned_cents=sum(caps) if caps else None,
        expected_cents=expected_cents,
        expected=expected,
        result_cents=result,
        result_with_expected_cents=result - expected_cents,
        rent_not_collected=rent_not_collected(store, asset_id, month, today),
    )
