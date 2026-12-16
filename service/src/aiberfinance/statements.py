"""Statements: uploading the files the owner downloads from the bank, and listing them.
Each file is read with the statement template that recognises it (ADR 0005), its lines
are kept once, and each new one joins its movement or else brings one, classified as a
notice's would be."""

from datetime import date, datetime
from functools import partial
from typing import Annotated, Any, Literal

from pydantic import Base64Bytes, BaseModel, ConfigDict, Field

from aiberfinance import caixabank_lines, openbank_lines
from aiberfinance.ai import AI, AnsweredBefore
from aiberfinance.built_in_rules import propose_built_in
from aiberfinance.changes import Change
from aiberfinance.incoming_payments import propose_incoming_payment
from aiberfinance.movements import propose_again
from aiberfinance.openbank_lines import LineShape
from aiberfinance.own_transfers import propose_own_transfer
from aiberfinance.proposals import Proposal, propose_expense
from aiberfinance.statement_formats import (
    NeedsReviewFile,
    StatementPreviews,
    propose_format,
)
from aiberfinance.statement_reader import ReadLine, UnreadableLine, read_statement
from aiberfinance.store import Store
from aiberfinance.store.statements import LinesCounted
from aiberfinance.trimming import trim


class StatementFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255)
    # A bank's file is tens of kilobytes; this leaves room for years of lines.
    content: Annotated[Base64Bytes, Field(max_length=5_000_000)]


class StatementUpload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    files: list[StatementFile] = Field(min_length=1, max_length=24)


class ImportedFile(Change):
    file_name: str
    outcome: Literal["imported"]
    lines_read: int
    lines_already_uploaded: int  # by an earlier upload: kept once
    lines_joined: int
    movements_created: list[int]  # from the lines that joined none


class RefusedFile(BaseModel):
    file_name: str
    outcome: Literal["refused"]
    detail: str  # why, in one Spanish sentence; nothing of it was kept


class UploadAnswer(BaseModel):
    files: list[
        Annotated[
            ImportedFile | RefusedFile | NeedsReviewFile, Field(discriminator="outcome")
        ]
    ]


class UploadedStatement(BaseModel):
    id: int
    file_name: str
    account: str
    covers_until: str  # the download day: what has arrived is known up to it
    uploaded_at: str


class Statements(BaseModel):
    statements: list[UploadedStatement]


def upload_statements(
    store: Store,
    upload: StatementUpload,
    now: datetime,
    ai: AI | None = None,
    previews: StatementPreviews | None = None,
    owner_name: str = "",
) -> UploadAnswer:
    """Each file on its own: one that cannot be taken leaves the others taken. A file of
    no known format is put to the AI, and answers a preview to approve. owner_name: a
    line that names the owner is a transfer, not an expense."""
    return UploadAnswer(
        files=[
            _upload(store, file, now, ai, previews, owner_name) for file in upload.files
        ]
    )


# The banks whose line shapes are read: each module's read_line and names_it.
_BANKS = {"openbank": openbank_lines, "caixabank": caixabank_lines}


def read_statements(store: Store) -> Statements:
    return Statements(
        statements=[UploadedStatement.model_validate(s) for s in store.statements()]
    )


def _upload(
    store: Store,
    file: StatementFile,
    now: datetime,
    ai: AI | None,
    previews: StatementPreviews | None,
    owner_name: str = "",
) -> ImportedFile | RefusedFile | NeedsReviewFile:
    file_name = trim(file.name) or "extracto"

    def refused(detail: str) -> RefusedFile:
        return RefusedFile(file_name=file_name, outcome="refused", detail=detail)

    for template in store.statement_templates():
        try:
            read = read_statement(file.content, template["definition"])
        except UnreadableLine as error:
            return refused(str(error))
        if read is not None:
            break
    else:
        if previews is not None and (
            preview := propose_format(file_name, file.content, ai, previews)
        ):
            return preview
        return refused(
            "No se reconoce este fichero como un extracto de un banco conocido."
        )
    account_id = store.bank_account(template["definition"]["bank"])
    if account_id is None:
        return refused(
            "No hay una sola cuenta del banco de este extracto a la que subirlo."
        )
    account = next(a["name"] for a in store.accounts() if a["id"] == account_id)
    bank = template["definition"]["bank"]
    # A credit card's file: its card is the account's one of that kind.
    card_id = None
    if card_kind := template["definition"].get("card"):
        card_id = store.one_card(account_id, card_kind)
        if card_id is None:
            return refused("No hay una sola tarjeta de esa cuenta a la que subirlo.")
    lines = [_line(store, bank, account_id, line, card_id) for line in read.lines]
    # The upload holds the store's write lock: a notice captured meanwhile would be
    # refused if the AI were awaited in it. Dry runs learn its questions, the AI is
    # asked with no lock held, and the upload runs on the answers. Expenses first: a
    # payment's question names the expenses it may pay back, with their categories.
    answers = AnsweredBefore()
    upload = partial(
        store.import_statement,
        account_id=account_id,
        template_id=template["id"],
        file_name=file_name,
        covers_until=read.covers_until or now.date().isoformat(),
        lines=lines,
        summary=lambda counted: _summary(file_name, account, counted),
        changed_at=now,
        propose=partial(_propose, ai=answers, owner_name=owner_name),
        propose_payment=partial(propose_again, ai=answers),
        names_it=_BANKS[bank].names_it if bank in _BANKS else lambda *_: False,
        card={"card_id": card_id, **(read.figures or {})} if card_id else None,
    )
    if ai is not None:
        upload(dry_run=True)
        answers.ask(ai, refunds=False)
        upload(dry_run=True)
        answers.ask(ai)
    change_id, counted = upload()
    return ImportedFile(
        file_name=file_name,
        outcome="imported",
        change_id=change_id,
        summary=_summary(file_name, account, counted),
        lines_read=counted.read,
        lines_already_uploaded=counted.already_uploaded,
        lines_joined=counted.joined,
        movements_created=counted.created,
    )


def _line(
    store: Store, bank: str, account_id: int, line: ReadLine, card_id: int | None
) -> dict[str, Any]:
    """What the store keeps of a line, the day it joins around and, under 'movement',
    what a movement made from it holds. Only the line shapes of the banks in _BANKS
    are known; any other line is its whole text, dated by the statement."""
    reads = _BANKS[bank].read_card_line if card_id and bank in _BANKS else None
    reads = reads or (_BANKS[bank].read_line if bank in _BANKS else None)
    shape = reads(line.raw_text) if reads else None
    if shape is None:  # the text names a merchant when money goes out, else says why
        shape = (
            LineShape(merchant=line.text)
            if line.amount_cents < 0
            else LineShape(memo=line.text)
        )
    day = shape.day or date.fromisoformat(line.value_date or line.booking_date)
    card = shape.card_last4 and store.card_by_last4(bank, shape.card_last4)
    stored = {k: v for k, v in vars(line).items() if k != "raw_text"}
    return stored | {
        "kind": shape.kind or "normal",  # a settlement or a top-up has no movement
        "day": day.isoformat(),
        "movement": {
            # The card only when it pays from this account: a guess could be another's.
            "card_id": card_id or (card[0] if card and card[1] == account_id else None),
            "day": day,
            "merchant": shape.merchant,
            "contact": shape.contact,
            "memo": shape.memo,
            "bizum_sent": shape.bizum_sent,
            "cash": shape.cash,
        },
    }


def _propose(
    store: Store, line: dict[str, Any], *, ai: AI | None, owner_name: str = ""
) -> Proposal:
    """As a notice's movement is proposed: an expense, or an incoming payment, unless it
    names the owner: then a transfer."""
    made = line["movement"]
    if own := propose_own_transfer(store, line, owner_name):
        return own
    if built_in := propose_built_in(store, line):
        return built_in
    if line["amount_cents"] < 0:
        return propose_expense(
            store,
            merchant=made["merchant"],
            memo=made["memo"],
            cost_cents=-line["amount_cents"],
            day=made["day"],
            contact=made["contact"],
            ai=ai,
        )
    return propose_incoming_payment(
        store,
        day=made["day"],
        amount_cents=line["amount_cents"],
        memo=made["memo"],
        contact=made["contact"],
        ai=ai,
    )


def _summary(file_name: str, account: str, counted: LinesCounted) -> str:
    def count(n: int, one: str, many: str) -> str:
        return f"{n} {one if n == 1 else many}"

    already = counted.already_uploaded
    return (
        f"Subido {file_name} a {account}: "
        f"{count(counted.read, 'línea leída', 'líneas leídas')}, "
        f"{count(already, 'ya subida', 'ya subidas') + ', ' if already else ''}"
        f"{count(counted.joined, 'juntada', 'juntadas')} y "
        f"{count(len(counted.created), 'movimiento nuevo', 'movimientos nuevos')}."
    )
