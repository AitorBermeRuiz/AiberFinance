"""A statement format the owner approved: its template, and the account it belongs to."""

import json
from typing import Any

from aiberfinance.store.base import StoreBase


class StatementFormatsStore(StoreBase):
    def approve_statement_format(
        self,
        *,
        name: str,
        definition: dict[str, Any],
        approved_at: str,
        new_account: dict[str, Any] | None,
    ) -> None:
        """Save the template, named name (a number is added when another has it), and
        first the bank account new_account describes (name, start_date,
        opening_balance_cents), of the bank the definition names; both or none."""
        with self._connect() as connection, connection:  # the second commits both
            connection.execute("BEGIN IMMEDIATE")
            if new_account is not None:
                connection.execute(
                    "INSERT INTO account (name, kind, bank, start_date, "
                    "opening_balance_cents) VALUES (:name, 'bank', :bank, "
                    ":start_date, :opening_balance_cents)",
                    new_account | {"bank": definition["bank"]},
                )
            taken = {
                n for (n,) in connection.execute("SELECT name FROM statement_template")
            }
            unique, number = name, 1
            while unique in taken:
                number += 1
                unique = f"{name} ({number})"
            connection.execute(
                "INSERT INTO statement_template (name, built_in, definition, "
                "approved_at) VALUES (?, 0, ?, ?)",
                (unique, json.dumps(definition), approved_at),
            )
