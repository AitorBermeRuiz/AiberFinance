"""What an account must keep to sit beside the others; the store checks it when an account
is saved and again when an undo puts one back."""

import sqlite3
from typing import Any, Literal


def account_problem(
    connection: sqlite3.Connection, account_id: int | None, fields: dict[str, Any]
) -> Literal["name_taken", "bank_taken", "kind_taken", "bank_on_non_bank"] | None:
    """Why an account with these fields could not sit beside the others: another has
    its name in any case, or its bank, or is the cash or investments account it would
    be a second of; or it is no bank account yet names a bank."""
    others = connection.execute(
        "SELECT name, bank, kind FROM account WHERE id IS NOT ?", (account_id,)
    ).fetchall()
    if any(o["name"].casefold() == fields["name"].casefold() for o in others):
        return "name_taken"
    if fields["kind"] != "bank" and any(o["kind"] == fields["kind"] for o in others):
        return "kind_taken"
    if fields["kind"] != "bank" and fields["bank"] is not None:
        return "bank_on_non_bank"
    if fields["bank"] is not None and any(o["bank"] == fields["bank"] for o in others):
        return "bank_taken"
    return None


class AccountInUse(Exception):
    pass


class AccountsCollide(Exception):
    def __init__(
        self,
        reason: Literal[
            "account_name_taken", "account_bank_taken", "account_kind_taken"
        ],
    ) -> None:
        self.reason = reason


_UNDO_REFUSAL: dict[
    str, Literal["account_name_taken", "account_bank_taken", "account_kind_taken"]
] = {
    "name_taken": "account_name_taken",
    "bank_taken": "account_bank_taken",
    "kind_taken": "account_kind_taken",
    "bank_on_non_bank": "account_kind_taken",
}
