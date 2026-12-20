"""What the owner writes about an asset: lo puesto, la fianza guardada and la deuda del
préstamo. Written by hand, never computed, and in no month's total."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from aiberfinance.assets.asset_month import NoSuchAsset
from aiberfinance.changes.changes import Change
from aiberfinance.movements.movements import euros
from aiberfinance.shared.bounds import NonNegativeCents
from aiberfinance.store import Store


class InvalidFigure(Exception):
    pass


class AssetFigures(BaseModel):
    """What the owner writes; one left out stays, a null unwrites it."""

    model_config = ConfigDict(extra="forbid")

    capital_cents: NonNegativeCents | None = None
    deposit_cents: NonNegativeCents | None = None


class LoanBalanceToWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount_cents: NonNegativeCents


def _said(cents: int | None) -> str:
    return "Sin apuntar" if cents is None else euros(cents)


def write_figures(
    store: Store, asset_id: int, figures: AssetFigures, now: datetime
) -> Change:
    given = figures.model_dump(exclude_unset=True)
    words = {"capital_cents": "lo puesto", "deposit_cents": "fianza guardada"}

    def summary(name: str, written: dict[str, int | None]) -> str:
        said = "; ".join(f"{words[k]}, {_said(v)}" for k, v in written.items())
        return f"{name}: {said or 'sin cambios'}."

    outcome = store.write_asset_figures(
        asset_id, given, summary=summary, changed_at=now
    )
    if outcome == "no_asset":
        raise NoSuchAsset("Ese origen no existe.")
    if outcome == "no_change":
        raise InvalidFigure("Eso ya está apuntado así: no hay nada que cambiar.")
    return Change(change_id=outcome[0], summary=outcome[1])


def write_loan_balance(
    store: Store, asset_id: int, day: date, written: LoanBalanceToWrite, now: datetime
) -> Change:
    if day > now.date():
        raise InvalidFigure(
            "No se puede apuntar la deuda de un día que aún no ha llegado."
        )
    outcome = store.write_loan_balance(
        asset_id,
        day.isoformat(),
        written.amount_cents,
        summary=lambda name: (
            f"{name}: deuda del préstamo el {day.isoformat()}, "
            f"{euros(written.amount_cents)}."
        ),
        changed_at=now,
    )
    if outcome == "no_asset":
        raise NoSuchAsset("Ese origen no existe.")
    return Change(change_id=outcome[0], summary=outcome[1])
