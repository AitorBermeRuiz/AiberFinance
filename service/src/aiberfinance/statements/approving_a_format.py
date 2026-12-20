"""The owner approves the template the AI proposed for a file, and the account it goes
to: the template is saved and the file is uploaded as any other bank's, which from now on
a template reads without the AI. Accounts are never created behind the owner's back: the
one suggested is created only when he accepts it."""

import base64
import re
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from aiberfinance.ai.port import AI
from aiberfinance.shared.bounds import Cents
from aiberfinance.statements.schemas import StatementFile, StatementUpload, UploadAnswer
from aiberfinance.statements.statement_formats import StatementPreviews
from aiberfinance.statements.statements import upload_statements
from aiberfinance.store import Store


class NoSuchPreview(Exception):
    pass


class CannotApprove(Exception):
    pass


NO_PREVIEW = "Ese extracto ya no está pendiente de aprobar: súbelo otra vez."


class NewAccount(BaseModel):
    """The minimal account: its name, the day it starts and the balance before it."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)
    start_date: date
    opening_balance_cents: Cents = 0


class ChosenAccount(BaseModel):
    """Where the file goes: the account suggested (new_account, as the owner left it) or
    the name of one that exists; one of the two."""

    model_config = ConfigDict(extra="forbid")

    new_account: NewAccount | None = None
    account: str | None = Field(default=None, max_length=60)

    @model_validator(mode="after")
    def _one_of_them(self) -> "ChosenAccount":
        if (self.new_account is None) == (self.account is None):
            raise ValueError("exactly one of new_account and account")
        return self


def accept_format(
    store: Store,
    previews: StatementPreviews,
    preview_id: int,
    chosen: ChosenAccount,
    now: datetime,
    ai: AI | None,
    owner_name: str = "",
) -> UploadAnswer:
    """Save the template for the account, creating it when asked, and upload the file."""
    waiting = previews.get(preview_id)
    if waiting is None:
        raise NoSuchPreview(NO_PREVIEW)
    accounts = store.accounts()
    if chosen.new_account is not None:
        new = chosen.new_account
        # The bank's name in a template: what the account is called, without its spaces.
        bank = re.sub(r"\W+", "", new.name).casefold()
        if not bank or any(
            a["name"].casefold() == new.name.casefold() for a in accounts
        ):
            raise CannotApprove("Ya hay una cuenta con ese nombre.")
        if any(a["bank"] == bank for a in accounts):
            raise CannotApprove(
                "Ya hay una cuenta de ese banco: elígela en vez de crear otra."
            )
        name, creating = (
            new.name,
            {
                "name": new.name,
                "start_date": new.start_date.isoformat(),
                "opening_balance_cents": new.opening_balance_cents,
            },
        )
    else:
        existing = next((a for a in accounts if a["name"] == chosen.account), None)
        if existing is None:
            raise CannotApprove("No hay ninguna cuenta con ese nombre.")
        if existing["kind"] != "bank" or existing["bank"] is None:
            raise CannotApprove("Esa cuenta no es de un banco: elige una de banco.")
        if store.bank_account(existing["bank"]) != existing["id"]:
            raise CannotApprove(
                "Hay más de una cuenta de ese banco: no se sabe a cuál subir el extracto."
            )
        bank, name, creating = existing["bank"], existing["name"], None
    store.approve_statement_format(
        name=f"{name}, cuenta",
        definition=waiting.template | {"bank": bank},
        approved_at=now.strftime("%Y-%m-%d %H:%M"),
        new_account=creating,
    )
    previews.drop(preview_id)
    file = StatementFile(
        name=waiting.file_name, content=base64.b64encode(waiting.content)
    )
    return upload_statements(
        store, StatementUpload(files=[file]), now, ai, previews, owner_name
    )
