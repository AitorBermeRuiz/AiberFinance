"""A store keeps the schema it was created with, so a changed schema is another version.
The built-in rows count: they define what a store of that version holds."""

from hashlib import sha256
from importlib.resources import files

from aiberfinance.store.base import SCHEMA_SHA256, SCHEMA_VERSION


def test_the_schema_is_the_one_recorded_for_its_version() -> None:
    package = files("aiberfinance")
    both = (
        package.joinpath("schema.sql").read_bytes()
        + package.joinpath("built_in.sql").read_bytes()
    )

    assert sha256(both).hexdigest() == SCHEMA_SHA256, (
        f"schema.sql or built_in.sql changed, but stores created at version "
        f"{SCHEMA_VERSION} still hold the old ones and must be refused: in store/base.py, "
        "bump SCHEMA_VERSION and record this new hash as SCHEMA_SHA256."
    )
