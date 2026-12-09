"""A store keeps the schema it was created with, so a changed schema is another version."""

from hashlib import sha256
from importlib.resources import files

from aiberfinance.store.base import SCHEMA_SHA256, SCHEMA_VERSION


def test_the_schema_is_the_one_recorded_for_its_version() -> None:
    schema = files("aiberfinance").joinpath("schema.sql").read_bytes()

    assert sha256(schema).hexdigest() == SCHEMA_SHA256, (
        f"schema.sql changed, but stores created at version {SCHEMA_VERSION} still "
        "hold the old schema and must be refused: in store/base.py, bump "
        "SCHEMA_VERSION and record this new hash as SCHEMA_SHA256."
    )
