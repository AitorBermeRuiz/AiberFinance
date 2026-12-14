"""Assets: what the owner holds that pays a rent."""

import sqlite3
from typing import Any

from aiberfinance.store.base import StoreBase


class AssetsStore(StoreBase):
    def assets(self) -> list[dict[str, Any]]:
        """Every asset: id and name, in name order."""
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute("SELECT id, name FROM asset ORDER BY name")
            return [dict(row) for row in rows]
