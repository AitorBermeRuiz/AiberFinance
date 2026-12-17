"""The built-in rules and statement templates are the product's: a store has them
whatever start-up data it is created with, even none."""

import sqlite3
from contextlib import closing
from pathlib import Path

from aiberfinance.store import Store


def test_a_store_opened_with_no_startup_data_has_the_built_in_rules_and_templates(
    tmp_path: Path,
) -> None:
    path = tmp_path / "store.db"
    Store(path).open()

    with closing(sqlite3.connect(path)) as connection:
        rules = {c for (c,) in connection.execute("SELECT built_in_code FROM rule")}
        templates = [
            n
            for (n,) in connection.execute(
                "SELECT name FROM statement_template WHERE built_in"
            )
        ]

    assert rules == {"atm", "category_in_memo"}
    assert templates == [
        "Openbank, cuenta",
        "Openbank, tarjeta de crédito",
        "CaixaBank, cuenta",
    ]
