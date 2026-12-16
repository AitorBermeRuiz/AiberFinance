"""Statements: uploading the files the owner downloads from the bank, and listing them.
Each file is read with the statement template that recognises it (ADR 0005), its lines
are kept once and each new one joins its movement."""

import re
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import Base64Bytes, BaseModel, ConfigDict, Field

from aiberfinance.changes import Change
from aiberfinance.statement_reader import ReadLine, UnreadableLine, read_statement
from aiberfinance.store import Store
from aiberfinance.store.statements import LinesCounted
from aiberfinance.trimming import trim

# Openbank writes a card purchase's real day in its text: "... EL 2026-11-03".
_DAY_IN_TEXT = re.compile(r"\bEL (\d{4}-\d{2}-\d{2})\b")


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
    lines_without_movement: int


class RefusedFile(BaseModel):
    file_name: str
    outcome: Literal["refused"]
    detail: str  # why, in one Spanish sentence; nothing of it was kept


class UploadAnswer(BaseModel):
    files: list[Annotated[ImportedFile | RefusedFile, Field(discriminator="outcome")]]


class UploadedStatement(BaseModel):
    id: int
    file_name: str
    account: str
    covers_until: str  # the download day: what has arrived is known up to it
    uploaded_at: str


class Statements(BaseModel):
    statements: list[UploadedStatement]


def upload_statements(
    store: Store, upload: StatementUpload, now: datetime
) -> UploadAnswer:
    """Each file on its own: one that cannot be taken leaves the others taken."""
    return UploadAnswer(files=[_upload(store, file, now) for file in upload.files])


def read_statements(store: Store) -> Statements:
    return Statements(
        statements=[UploadedStatement.model_validate(s) for s in store.statements()]
    )


def _upload(
    store: Store, file: StatementFile, now: datetime
) -> ImportedFile | RefusedFile:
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
        return refused(
            "No se reconoce este fichero como un extracto de un banco conocido."
        )
    account_id = store.bank_account(template["definition"]["bank"])
    if account_id is None:
        return refused(
            "No hay una sola cuenta del banco de este extracto a la que subirlo."
        )
    account = next(a["name"] for a in store.accounts() if a["id"] == account_id)
    change_id, counted = store.import_statement(
        account_id=account_id,
        template_id=template["id"],
        file_name=file_name,
        covers_until=read.covers_until or now.date().isoformat(),
        lines=[vars(line) | {"day": _day(line)} for line in read.lines],
        summary=lambda counted: _summary(file_name, account, counted),
        changed_at=now,
    )
    return ImportedFile(
        file_name=file_name,
        outcome="imported",
        change_id=change_id,
        summary=_summary(file_name, account, counted),
        lines_read=counted.read,
        lines_already_uploaded=counted.already_uploaded,
        lines_joined=counted.joined,
        lines_without_movement=counted.without_movement,
    )


def _day(line: ReadLine) -> str:
    """The line's real day: the one its text carries, else its value date, else the
    bank's operation date."""
    if found := _DAY_IN_TEXT.search(line.text):
        try:
            return date.fromisoformat(found.group(1)).isoformat()
        except ValueError:
            pass
    return line.value_date or line.booking_date


def _summary(file_name: str, account: str, counted: LinesCounted) -> str:
    def lines(count: int, one: str, many: str) -> str:
        return f"{count} {one if count == 1 else many}"

    already = counted.already_uploaded
    return (
        f"Subido {file_name} a {account}: "
        f"{lines(counted.read, 'línea leída', 'líneas leídas')}, "
        f"{lines(already, 'ya subida', 'ya subidas') + ', ' if already else ''}"
        f"{lines(counted.joined, 'juntada', 'juntadas')} y "
        f"{counted.without_movement} sin movimiento."
    )
