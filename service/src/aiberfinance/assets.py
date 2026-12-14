"""Assets (origen): what the owner holds that pays a rent."""

from pydantic import BaseModel

from aiberfinance.store import Store


class Asset(BaseModel):
    id: int
    name: str


class Assets(BaseModel):
    assets: list[Asset]


def read_assets(store: Store) -> Assets:
    """For the income rule's form; the Assets screen grows it."""
    return Assets(assets=[Asset.model_validate(a) for a in store.assets()])
