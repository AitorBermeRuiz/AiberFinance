"""Assets (origen): what the owner holds that pays a rent."""

from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, StringConstraints

from aiberfinance.store import Store
from aiberfinance.store.base import RENTAS

Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


class LoanBalance(BaseModel):
    date: str  # 'YYYY-MM-DD'
    amount_cents: int


class Repaid(BaseModel):
    since: str  # the first balance's day
    cents: int  # what the balance fell since then, to the latest one


class Asset(BaseModel):
    id: int
    name: str
    fixed: bool  # the flat's: it cannot be removed
    # What the owner writes, null until he does: the screen says «Sin apuntar», never 0.
    capital_cents: int | None
    deposit_cents: int | None
    loan_balances: list[LoanBalance]  # oldest first
    repaid: Repaid | None  # from two balances on


class Assets(BaseModel):
    assets: list[Asset]


class NewAsset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Text


class CannotAddAsset(Exception):
    pass


def asset_problem(category: str | None, asset: str | None) -> str | None:
    """What is wrong with an income's asset, in a sentence: Rentas always has one, and
    nothing else does. Each area raises it as its own refusal."""
    if category == RENTAS and asset is None:
        return "Un ingreso de Rentas necesita su origen: di qué lo paga."
    if category != RENTAS and asset is not None:
        return "Solo un ingreso de Rentas lleva origen."
    return None


def read_assets(store: Store) -> Assets:
    """For the forms that pick an origin and the Piso screen's own figures."""
    return Assets(assets=[_asset(a) for a in store.assets()])


def _asset(stored: dict[str, Any]) -> Asset:
    balances = stored["loan_balances"]
    repaid = (
        Repaid(
            since=balances[0]["date"],
            cents=balances[0]["amount_cents"] - balances[-1]["amount_cents"],
        )
        if len(balances) > 1
        else None
    )
    return Asset.model_validate(stored | {"repaid": repaid})


def add_asset(store: Store, new: NewAsset) -> Asset:
    """Its income counts whole: only the flat's measures a result. Not undoable, and
    nothing removes one, so a typo is a name the owner lives with."""
    # shortcut: compared by code over every asset, a handful; a unique index on the
    # folded name would need a schema change.
    taken = any(a["name"].casefold() == new.name.casefold() for a in store.assets())
    outcome = None if taken else store.add_asset(new.name)
    if outcome is None or outcome == "name_taken":
        raise CannotAddAsset(f"Ya hay un origen llamado «{new.name}».")
    return Asset(
        id=outcome,
        name=new.name,
        fixed=False,
        capital_cents=None,
        deposit_cents=None,
        loan_balances=[],
        repaid=None,
    )
