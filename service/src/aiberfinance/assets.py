"""Assets (origen): what the owner holds that pays a rent."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from aiberfinance.store import Store
from aiberfinance.store.assets import RENTAS

Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


class Asset(BaseModel):
    id: int
    name: str
    fixed: bool  # the flat's: it cannot be removed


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
    """For the forms that pick an origin; the Assets screen grows it."""
    return Assets(assets=[Asset.model_validate(a) for a in store.assets()])


def add_asset(store: Store, new: NewAsset) -> Asset:
    """Its income counts whole: only the flat's measures a result. Not undoable, and
    nothing removes one, so a typo is a name the owner lives with."""
    # shortcut: compared by code over every asset, a handful; a unique index on the
    # folded name would need a schema change.
    taken = any(a["name"].casefold() == new.name.casefold() for a in store.assets())
    outcome = None if taken else store.add_asset(new.name)
    if outcome is None or outcome == "name_taken":
        raise CannotAddAsset(f"Ya hay un origen llamado «{new.name}».")
    return Asset(id=outcome, name=new.name, fixed=False)
