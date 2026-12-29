"""The owner approves the template the AI proposed for a file, and the account it goes
to: the template is saved and the file is uploaded as any other bank's, which from now on
a template reads without the AI. Accounts are never created behind the owner's back: the
one suggested is created only when he accepts it."""

import base64
import re
from datetime import datetime

from aiberfinance.ai.port import AI
from aiberfinance.statements.schemas import (
    ChosenAccount,
    StatementFile,
    StatementUpload,
    UploadAnswer,
    UploadUnderWay,
)
from aiberfinance.statements.statement_formats import StatementPreviews
from aiberfinance.statements.statements import upload_statements
from aiberfinance.store import Store


class NoSuchPreview(Exception):
    pass


class CannotApprove(Exception):
    pass


NO_PREVIEW = "Ese extracto ya no está pendiente de aprobar: súbelo otra vez."


def accept_format(
    store: Store,
    previews: StatementPreviews,
    preview_id: int,
    chosen: ChosenAccount,
    now: datetime,
    ai: AI | None,
    owner_name: str = "",
    under_way: UploadUnderWay | None = None,
) -> UploadAnswer:
    """Save the template for the account, creating it when asked, and upload the file,
    whose steps go on from those of its preview."""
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
        name=waiting.file_name,
        content=base64.b64encode(waiting.file.content),
        load_before_start=waiting.file.load_before_start,
    )
    return upload_statements(
        store,
        StatementUpload(files=[file]),
        now,
        ai,
        previews,
        owner_name,
        under_way,
        [waiting.steps.model_copy(update={"outcome": None})],
    )
