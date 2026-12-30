"""A statement no template reads (ADR 0005): the AI describes its layout once from its
first rows, code reads the whole file with that template, and the owner is shown what
was read, with the account it would go to, before anything is stored."""

from dataclasses import dataclass
from typing import Any

from aiberfinance.ai.port import (
    AI,
    AIUnavailable,
    TemplateProposal,
    TemplateQuestion,
    ask_statement_template,
)
from aiberfinance.shared.trimming import trim
from aiberfinance.statements.schemas import (
    FileSteps,
    NeedsReviewFile,
    PreviewLine,
    StatementFile,
    SuggestedAccount,
)
from aiberfinance.statements.statement_reader import (
    ReadStatement,
    Sample,
    UnreadableLine,
    read_statement,
    sample,
)

PREVIEW_LINES = 10
# How many files waiting for approval are kept, the oldest forgotten first.
KEPT = 8
_DATA = ("booking_date", "value_date", "text", "more_text", "amount", "balance")


@dataclass(frozen=True)
class Waiting:
    file: StatementFile  # as it was sent
    file_name: str  # trimmed
    template: dict[str, Any]  # without its bank: the account chosen says which
    steps: FileSteps  # so far: once approved, the upload goes on from them


class StatementPreviews:
    """The files that await the owner's approval, in memory: a restart forgets them and
    the owner uploads the file again. shortcut: kept in the process, not the store (nothing
    is stored before approval); persist them if a restart in between ever hurts."""

    def __init__(self) -> None:
        self._waiting: dict[int, Waiting] = {}
        self._last = 0

    def add(self, waiting: Waiting) -> int:
        self._last += 1
        self._waiting[self._last] = waiting
        for forgotten in list(self._waiting)[:-KEPT]:
            del self._waiting[forgotten]
        return self._last

    def get(self, preview_id: int) -> Waiting | None:
        return self._waiting.get(preview_id)

    def drop(self, preview_id: int) -> None:
        self._waiting.pop(preview_id, None)


def propose_format(
    file: StatementFile, ai: AI | None, previews: StatementPreviews, steps: FileSteps
) -> NeedsReviewFile | None:
    """The preview of a file the AI describes and code reads whole; None when it is no
    table, there is no AI, it does not answer or what it says does not read the file.
    Nothing is stored, and no store lock is held while the AI is waited for. steps: the
    file's, which tell how far this has got."""
    opened = sample(file.content)
    if opened is None:
        return None
    question = TemplateQuestion(
        kind=opened.table,  # type: ignore[arg-type]
        rows=tuple(tuple(row) for row in opened.rows),
    )
    steps.asked_columns = ai is not None
    try:
        proposal = ask_statement_template(ai, question)
    except AIUnavailable:
        return None
    if proposal is None:
        return None
    template = _template(opened, proposal)
    try:
        read = read_statement(file.content, template | {"bank": ""})
    except UnreadableLine:
        return None
    if read is None or not read.lines:
        return None
    steps.columns = template["columns"]
    steps.step = "reading"
    steps.lines_read = len(read.lines)
    steps.outcome = "needs_review"
    waiting = Waiting(file, steps.file_name, template, steps)
    return NeedsReviewFile(
        file_name=steps.file_name,
        outcome="needs_review",
        preview_id=previews.add(waiting),
        lines_read=len(read.lines),
        lines=[
            PreviewLine(
                date=line.booking_date,
                text=line.text,
                amount_cents=line.amount_cents,
                balance_cents=line.balance_cents,
            )
            for line in read.lines[:PREVIEW_LINES]
        ],
        suggested_account=_suggested(proposal, read),
        steps=steps,
    )


def _template(opened: Sample, proposal: TemplateProposal) -> dict[str, Any]:
    """The template, bank aside: what code needs to open this kind of file, and what the
    AI said of the columns, dates and amounts. A binary Excel's cells are written by code
    as yyyy-mm-dd and with a point, whatever the AI says."""
    columns = {d: c for d, c in proposal.columns.items() if d in _DATA and c}
    template: dict[str, Any] = {
        "table": opened.table,
        "columns": columns,
        "date_format": proposal.date_format,
        "decimal_mark": proposal.decimal_mark,
        "newest_first": proposal.newest_first,
    }
    if opened.encoding:
        template["encoding"] = opened.encoding
    if opened.delimiter:
        template["delimiter"] = opened.delimiter
    if opened.table == "xls":
        template |= {"date_format": "%Y-%m-%d", "decimal_mark": "."}
    return template


def _suggested(proposal: TemplateProposal, read: ReadStatement) -> SuggestedAccount:
    oldest = read.lines[0]
    opening = (
        oldest.balance_cents - oldest.amount_cents
        if oldest.balance_cents is not None
        else 0
    )
    return SuggestedAccount(
        name=trim(proposal.bank_name)[:60] or "Banco nuevo",
        start_date=oldest.booking_date,
        opening_balance_cents=opening,
    )
