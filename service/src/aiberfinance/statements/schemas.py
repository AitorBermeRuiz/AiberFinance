"""The statements area's request and response models: what its endpoints take and give."""

from typing import Annotated, Literal

from pydantic import Base64Bytes, BaseModel, ConfigDict, Field

from aiberfinance.changes.schemas import Change
from aiberfinance.recurring.recurring import RecurringChange
from aiberfinance.recurring.repeat_suggestions import RepeatSuggestion
from aiberfinance.shared.bounds import Id
from aiberfinance.statements.statement_formats import NeedsReviewFile


class StatementFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255)
    # A bank's file is tens of kilobytes; this leaves room for years of lines.
    content: Annotated[Base64Bytes, Field(max_length=5_000_000)]


class StatementUpload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    files: list[StatementFile] = Field(min_length=1, max_length=24)


class CategoryChanged(BaseModel):
    """What an upload changed of what an expense category spent in a month."""

    month: str  # 'YYYY-MM'
    category: str
    before_cents: int
    after_cents: int
    over_cap_cents: int | None  # by how much the upload pushed it past its cap


class ImportedFile(Change):
    file_name: str
    outcome: Literal["imported"]
    lines_read: int
    lines_already_uploaded: int  # by an earlier upload: kept once
    lines_joined: int
    movements_created: list[int]  # from the lines that joined none
    lines_corrected: int  # of the joined, those whose movement took the line's amount
    categories_changed: list[CategoryChanged]  # by month, then category
    # The stretches this upload left missing, where its balances do not chain.
    warning: str | None
    recurring_missed: list[RecurringChange]  # payments this upload declared «No llegó»
    recurring_changed: list[RecurringChange]  # whose charge arrived with another amount
    repeat_suggestions: list[RepeatSuggestion]  # «¿Se repite cada mes?» it brought


class Separated(Change):
    movement_created: int  # the line's own, classified as a notice's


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


class JoinByHand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line_id: Id
