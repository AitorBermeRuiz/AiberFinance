"""Assets (origen): what the owner holds that pays a rent."""

from typing import Any

from aiberfinance.assets.schemas import Asset, Assets, NewAsset, Repaid
from aiberfinance.store import Store
from aiberfinance.store.base import RENTAS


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
