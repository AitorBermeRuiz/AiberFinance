"""The statements area's request and response models: what its endpoints take and give."""

from datetime import date
from typing import Annotated, Literal

from pydantic import Base64Bytes, BaseModel, ConfigDict, Field, model_validator

from aiberfinance.changes.schemas import Change
from aiberfinance.recurring.schemas import RecurringChange, RepeatSuggestion
from aiberfinance.shared.bounds import Cents, Id


class AIQuestions(BaseModel):
    """How far the AI is through the questions of one kind an upload has for it."""

    total: int
    asked: int
    failed: int  # of the asked, those it did not answer: the fallbacks decide


class BeforeStart(BaseModel):
    """The lines of a file left out because the bank booked them before the start date
    of the account, or of the credit card, it goes to."""

    lines: int
    start_date: str


class FileSteps(BaseModel):
    """How far a file's upload has got and what each step found; what is not known yet
    is None. It stays at the step where it was refused or waits for approval."""

    file_name: str
    step: Literal["waiting", "template", "reading", "classifying", "saving"]
    outcome: Literal["imported", "needs_review", "refused"] | None
    detail: str | None  # why it was refused
    template: str | None  # the name of the saved one that reads it
    asked_columns: bool  # no saved one did: the AI was asked for its columns
    columns: dict[str, str] | None  # the file's header of each datum, as it said
    lines_read: int | None  # all of the file's, also those left out
    before_start: BeforeStart | None = None  # None too when they are loaded on purpose
    lines_new: int | None
    expenses: AIQuestions  # their category
    payments: AIQuestions  # what they pay back
    lines_joined: int | None
    movements_created: int | None

    @classmethod
    def none_yet(cls, file_name: str) -> "FileSteps":
        none = AIQuestions(total=0, asked=0, failed=0)
        return cls(
            file_name=file_name,
            step="waiting",
            outcome=None,
            detail=None,
            template=None,
            asked_columns=False,
            columns=None,
            lines_read=None,
            lines_new=None,
            expenses=none,
            payments=none,
            lines_joined=None,
            movements_created=None,
        )


class UploadUnderWay(BaseModel):
    files: list[FileSteps]  # in the order they were sent; none when nothing goes on


class PreviewLine(BaseModel):
    date: str
    text: str  # trimmed, as it would be stored
    amount_cents: int
    balance_cents: int | None


class SuggestedAccount(BaseModel):
    name: str
    start_date: str  # the day of the oldest line
    opening_balance_cents: int  # the balance before it, 0 when the file has none


class NeedsReviewFile(BaseModel):
    file_name: str
    outcome: Literal["needs_review"]
    preview_id: int
    lines_read: int
    lines: list[PreviewLine]  # the first ones, oldest first
    suggested_account: SuggestedAccount
    steps: FileSteps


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


class MissingStretch(BaseModel):
    after: str  # the day of the last line before the gap
    before: str  # the day of the first line after it


class LineWithoutMovement(BaseModel):
    id: int  # to mark it by hand as a settlement or a top-up
    date: str
    text: str
    amount_cents: int


class LineToJoin(BaseModel):
    id: int
    date: str  # the bank's operation date
    text: str
    amount_cents: int
    movement_id: int | None  # the movement the line brought, which joining deletes


class MovementWithoutLine(BaseModel):
    id: int
    date: str
    text: str
    amount_cents: int
    # A statement of its account covers five days past its date: the owner decides
    # whether it existed, which line it is or which account it belongs to.
    flagged: bool
    lines_to_join: list[LineToJoin]  # its account's, its direction, near its date


class CorrectedAmount(BaseModel):
    """A movement whose statement line joined it with another amount, which it took."""

    id: int
    date: str
    text: str
    amount_cents: int  # the statement's
    notice_amount_cents: int


class AccountReconciliation(BaseModel):
    account: str
    squared: bool
    no_line_missing: bool  # the balances of the lines chain
    every_line_has_movement: bool  # settlements and top-ups aside
    no_movement_without_line: bool  # from the account's start date up to the month
    uploads_reach_the_5th: bool  # of the next month
    missing_stretches: list[MissingStretch]  # those that touch the month
    lines_without_movement: list[LineWithoutMovement]
    movements_without_line: list[MovementWithoutLine]
    # Dated in the month, each to separate if its join was wrong.
    corrected_amounts: list[CorrectedAmount]


class CardReconciliation(BaseModel):
    """A credit card, squared by the same four checks but the balance chain: its lines
    sum its file's total instead."""

    card: str
    squared: bool
    lines_sum_the_file_total: bool
    every_line_has_movement: bool  # settlements and top-ups are lines of the account
    no_movement_without_line: bool
    uploads_reach_the_5th: bool
    unsettled_cents: int  # opening figure plus purchases minus settlements
    unsettled_matches_the_file: (
        bool | None
    )  # limit minus available; None without a file
    lines_without_movement: list[LineWithoutMovement]
    movements_without_line: list[MovementWithoutLine]


class BalanceEquation(BaseModel):
    """Why the system's balance is not the bank's: bank balance - unsettled + what is
    left on the virtual card = system balance (ADR 0004)."""

    account: str
    bank_balance_cents: int | None  # None while no line says it
    unsettled_cents: int
    loaded_cents: int  # onto the virtual card, by top-ups
    returned_cents: int  # taken back from it to the account
    spent_cents: int  # with the virtual card
    left_cents: int  # its opening figure plus loaded minus returned and spent
    system_balance_cents: int
    holds: bool


class Reconciliation(BaseModel):
    month: str  # 'YYYY-MM'
    sheets: bool  # from the old spreadsheet: nothing to square, so no account nor card
    accounts: list[AccountReconciliation]  # bank accounts
    cards: list[CardReconciliation]  # credit cards
    balance_equations: list[BalanceEquation]  # accounts that have such cards


class LineKind(BaseModel):
    """What the line is: the settlement of the credit card or the top-up of the virtual
    card, which is money taken back from it when the amount is positive."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["settlement", "topup"]


class StatementFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255)
    # A bank's file is tens of kilobytes; this leaves room for years of lines.
    content: Annotated[Base64Bytes, Field(max_length=5_000_000)]
    # Also the lines booked before the start date, which are left out otherwise.
    load_before_start: bool = False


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


class FirmSurplus(BaseModel):
    """What is left over in a month its statements have settled, when it is not what the
    reminder said."""

    month: str  # 'YYYY-MM'
    surplus_cents: int  # 0 when nothing is left over
    reminded_cents: int


class ImportedFile(Change):
    file_name: str
    outcome: Literal["imported"]
    lines_read: int  # all of the file's, also those left out (steps.before_start)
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
    firm_surpluses: list[FirmSurplus]  # this upload settled, oldest month first
    steps: FileSteps


class Separated(Change):
    movement_created: int  # the line's own, classified as a notice's


class RefusedFile(BaseModel):
    file_name: str
    outcome: Literal["refused"]
    detail: str  # why, in one Spanish sentence; nothing of it was kept
    steps: FileSteps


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
