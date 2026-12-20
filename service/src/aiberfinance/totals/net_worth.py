"""Net worth at cost: what the store already says the owner has put into his accounts,
the flat and the loan, at each year's end (today for the year in progress). What the
flat and the investments are worth is not recorded yet (#103), so it is never in it."""

from datetime import date
from typing import Literal

from pydantic import BaseModel

from aiberfinance.assets.assets import Asset, read_assets
from aiberfinance.store import Store

Missing = Literal["unwritten", "before_start", "before_flat"]


class NetWorthPart(BaseModel):
    name: str
    kind: Literal["bank", "cash", "investments", "flat_capital", "loan_repaid"]
    cents: int | None  # None: missing, never 0
    missing: Missing | None
    start_date: (
        str | None
    )  # when it is missing «antes del arranque»: the account's start


class NetWorthYear(BaseModel):
    year: int
    as_of: str  # 'YYYY-MM-DD': 31 December, or today for the year in progress
    in_progress: bool  # carries `*`
    parts: list[NetWorthPart]
    # A closed year whose total carries the flat's capital as written today: the capital
    # has no date of its own.
    uses_todays_capital: bool
    total_cents: int  # what is known: the parts that are not missing
    # Worth the screen says it lacks, pointing to #103.
    missing_values: list[Literal["flat_value", "investments_value"]]


class NetWorth(BaseModel):
    years: list[NetWorthYear]  # the years with movements and this one, oldest first


def _loan_repaid(flat: Asset | None, as_of: str) -> int | None:
    """The first balance less the last one up to the date. Anything repaid before the
    first entry is not counted."""
    entries = [b for b in (flat.loan_balances if flat else []) if b.date <= as_of]
    return entries[0].amount_cents - entries[-1].amount_cents if entries else None


def read_net_worth(store: Store, today: date) -> NetWorth:
    years = sorted(
        {y for y in store.movement_years() if y <= today.year} | {today.year}
    )
    flat = next((a for a in read_assets(store).assets if a.fixed), None)
    # The capital counts from the year of the flat's first movement; a flat with none
    # yet cannot be dated, so it counts in every year shown.
    flat_years = store.asset_years(flat.id) if flat else []
    capital_from = flat_years[0] if flat_years else years[0]
    return NetWorth(years=[_year(store, flat, y, today, capital_from) for y in years])


def _year(
    store: Store, flat: Asset | None, year: int, today: date, capital_from: int
) -> NetWorthYear:
    in_progress = year == today.year
    as_of = today.isoformat() if in_progress else f"{year}-12-31"
    parts = [
        NetWorthPart(
            name=a["name"],
            kind=a["kind"],
            cents=None if a["start_date"] > as_of else a["balance_cents"],
            missing="before_start" if a["start_date"] > as_of else None,
            start_date=a["start_date"] if a["start_date"] > as_of else None,
        )
        for a in store.account_figures(as_of)
    ]
    before_flat = year < capital_from
    capital = None if before_flat or not flat else flat.capital_cents
    repaid = _loan_repaid(flat, as_of)
    parts += [
        NetWorthPart(
            name="Piso: lo puesto",
            kind="flat_capital",
            cents=capital,
            missing="before_flat"
            if before_flat
            else None
            if capital is not None
            else "unwritten",
            start_date=None,
        ),
        NetWorthPart(
            name="Piso: préstamo amortizado",
            kind="loan_repaid",
            cents=repaid,
            missing=None if repaid is not None else "unwritten",
            start_date=None,
        ),
    ]
    return NetWorthYear(
        year=year,
        as_of=as_of,
        in_progress=in_progress,
        parts=parts,
        uses_todays_capital=capital is not None and not in_progress,
        total_cents=sum(p.cents for p in parts if p.cents is not None),
        missing_values=["flat_value", "investments_value"],
    )
