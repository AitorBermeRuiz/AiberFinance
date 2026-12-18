"""Assets: what the owner holds that pays a rent."""

import sqlite3
from typing import Any, Literal

from aiberfinance.store.base import StoreBase

# The income category whose every income carries an asset (glossary: Rentas). Owner's
# start-up data names it, not the schema, so it is kept fixed in code (no rename, no
# retiring). shortcut: Rentas is found by name, until a category flag in the schema.
RENTAS = "Rentas"


class AssetsStore(StoreBase):
    def assets(self) -> list[dict[str, Any]]:
        """Every asset: id, name and fixed (permanent, or a category points to it: it
        cannot be removed), in name order."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT id, name,
                       permanent OR EXISTS (SELECT 1 FROM category
                                             WHERE asset_id = asset.id) AS fixed
                  FROM asset ORDER BY name
                """
            )
            return [dict(row) | {"fixed": bool(row["fixed"])} for row in rows]

    def add_asset(self, name: str) -> int | Literal["name_taken"]:
        """Add an asset; its id."""
        with self._connect() as connection, connection:  # the second commits all
            try:
                cursor = connection.execute(
                    "INSERT INTO asset (name) VALUES (?)", (name,)
                )
            except sqlite3.IntegrityError:
                return "name_taken"
            assert cursor.lastrowid is not None
            return cursor.lastrowid
