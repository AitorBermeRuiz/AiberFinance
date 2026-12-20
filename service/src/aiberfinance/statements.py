"""Statements: uploading the files the owner downloads from the bank, and listing them.
Each file is read with the statement template that recognises it (ADR 0005), its lines
are kept once, and each new one joins its movement or else brings one, classified as a
notice's would be."""

from collections import Counter
from collections.abc import Callable
from datetime import date, datetime, timedelta
from functools import partial
from typing import Annotated, Any, Literal

from pydantic import Base64Bytes, BaseModel, ConfigDict, Field

from aiberfinance import caixabank_lines, openbank_lines
from aiberfinance.ai.port import AI, AnsweredBefore
from aiberfinance.capture.same_as import CannotJoin
from aiberfinance.changes.changes import Change
from aiberfinance.movements.movements import (
    NoSuchMovement,
    describe,
    on_removal,
    propose_again,
    read_movement,
)
from aiberfinance.openbank_lines import LineShape
from aiberfinance.recurring.recurring import (
    BOUNDARY_DAYS,
    RecurringChange,
    declared_by_uploads,
    read_recurring,
)
from aiberfinance.recurring.repeat_suggestions import (
    RepeatSuggestion,
    brought_since,
    repeat_suggestions,
)
from aiberfinance.rules.built_in_rules import propose_built_in
from aiberfinance.rules.incoming_payments import propose_incoming_payment
from aiberfinance.rules.own_transfers import propose_own_transfer
from aiberfinance.rules.proposals import Proposal, propose_expense
from aiberfinance.shared.bounds import Id
from aiberfinance.shared.trimming import trim
from aiberfinance.statement_formats import (
    NeedsReviewFile,
    StatementPreviews,
    propose_format,
)
from aiberfinance.statement_lines import NoSuchLine
from aiberfinance.statement_reader import ReadLine, UnreadableLine, read_statement
from aiberfinance.store import Store
from aiberfinance.store.statements import LinesCounted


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


class NotJoined(Exception):
    pass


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
    covers_until = read.covers_until or now.date().isoformat()
    answers = AnsweredBefore()
    upload = partial(
        store.import_statement,
        account_id=account_id,
        template_id=template["id"],
        file_name=file_name,
        covers_until=covers_until,
        lines=lines,
        summary=lambda counted: _summary(file_name, account, counted),
        changed_at=now,
        propose=partial(_propose, ai=answers, owner_name=owner_name),
        propose_payment=partial(propose_again, ai=answers),
        names_it=_BANKS[bank].names_it if bank in _BANKS else lambda *_: False,
        card={"card_id": card_id, **(read.figures or {})} if card_id else None,
    )
    # Only the gaps this upload opens: an older one was warned of then.
    missing_before = _stretches(store, account_id)
    # A line joins a movement up to three days from its day, which may be another month.
    # shortcut: an older expense a new payment pays back may be in a month not read
    # here; read the months of the expenses it pays back if the summary must say so.
    months = sorted(
        {
            (date.fromisoformat(line["day"]) + timedelta(days=shift)).isoformat()[:7]
            for line in lines
            for shift in (-3, 0, 3)
        }
    )
    spent_before = _spent(store, months)
    # Recurring payments read over the months this upload can change: from the one a
    # first line fulfils (up to a week before it, as a late charge fulfils the month
    # before), and from the month of the day five days before the coverage so far (a payment due
    # after that day is newly past its five days), to the download day's.
    covered_before = next(
        (a["uploaded_until"] for a in store.bank_accounts() if a["id"] == account_id),
        None,
    )
    reach = date.fromisoformat(covered_before or covers_until) - timedelta(days=5)
    fulfilled_from = [
        (date.fromisoformat(line["day"]) - timedelta(days=BOUNDARY_DAYS)).isoformat()[
            :7
        ]
        for line in sorted(lines, key=lambda line: line["day"])[:1]
    ]
    recurring_months = _months_between(
        min([reach.isoformat()[:7], *fulfilled_from]),
        # A charge up to a week past the download day may fulfil the next month's payment.
        _next_month(covers_until[:7]),
    )
    recurring_before = {m: read_recurring(store, m) for m in recurring_months}
    this_month = now.strftime("%Y-%m")
    suggested_before = repeat_suggestions(store, this_month)
    change_id, counted = _answered_first(upload, answers, ai)
    # A file with no new line changed nothing: what others wrote meanwhile is not its.
    added = counted.read > counted.already_uploaded
    opened = _stretches(store, account_id) - missing_before if added else Counter()
    missed, changed = declared_by_uploads(store, recurring_months, recurring_before)
    return ImportedFile(
        file_name=file_name,
        outcome="imported",
        change_id=change_id,
        summary=_summary(file_name, account, counted),
        lines_read=counted.read,
        lines_already_uploaded=counted.already_uploaded,
        lines_joined=counted.joined,
        movements_created=counted.created,
        lines_corrected=counted.corrected,
        categories_changed=_changed(store, months, spent_before) if added else [],
        warning=" ".join(
            f"Falta un tramo del extracto entre el {_written(after)} y el "
            f"{_written(before)}: sube el fichero que lo cubre."
            for after, before in sorted(opened.elements())
        )
        or None,
        recurring_missed=missed,
        recurring_changed=changed,
        repeat_suggestions=brought_since(store, this_month, suggested_before),
    )


def _next_month(month: str) -> str:
    year, number = int(month[:4]), int(month[5:])
    return f"{year + (number == 12):04}-{number % 12 + 1:02}"


def _months_between(first: str, last: str) -> list[str]:
    """'2026-09', '2026-11' as ['2026-09', '2026-10', '2026-11']; just first when it
    is after last."""
    year, month = int(first[:4]), int(first[5:])
    months = []
    while f"{year:04}-{month:02}" <= max(first, last):
        months.append(f"{year:04}-{month:02}")
        year, month = year + (month == 12), month % 12 + 1
    return months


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


def separate(
    store: Store, movement_id: int, now: datetime, ai: AI | None, owner_name: str = ""
) -> Separated:
    """Separate a wrong join: the movement as it was before its line joined it, with
    its notice's amount, and the line a movement of its own, classified as an
    upload's (owner_name as the upload's)."""
    movement = read_movement(store, movement_id)
    line = store.joined_line(movement_id)
    if line is None:
        raise NotJoined(
            "Ese movimiento no está juntado con ninguna línea del extracto."
        )
    row = _stored(store, line)
    answers = AnsweredBefore()
    summary = f"Separada la línea del extracto de {describe(movement)}."
    separated = _answered_first(
        partial(
            store.separate,
            movement_id,
            row,
            summary=summary,
            changed_at=now,
            propose=partial(_propose, ai=answers, owner_name=owner_name),
            propose_payment=partial(propose_again, ai=answers),
        ),
        answers,
        ai,
    )
    if separated is None:  # separated or deleted between the read and the write
        raise NotJoined(
            "Ese movimiento no está juntado con ninguna línea del extracto."
        )
    change_id, created = separated
    return Separated(change_id=change_id, summary=summary, movement_created=created)


class JoinByHand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line_id: Id


_NOT_JOINED = {
    "has_line": "Ese movimiento ya está juntado con una línea del extracto.",
    "line_taken": "Esa línea del extracto ya está juntada con otro movimiento.",
    "paired": "Esa línea es una transferencia con un movimiento de otro banco, que se borraría con ella.",
    "mismatch": "Esa línea del extracto es de otra cuenta o va en la otra dirección.",
    "amount": "Ese movimiento solo se junta con una línea de su mismo importe.",
}


def join_by_hand(
    store: Store, movement_id: int, choice: JoinByHand, now: datetime, ai: AI | None
) -> Change:
    """Join the movement with the line the owner chose, as an upload joins them; the
    movement the line brought, if it did, is deleted."""
    movement = read_movement(store, movement_id)
    line = store.statement_line(choice.line_id)
    if line is None:
        raise NoSuchLine("Esa línea del extracto no existe.")
    answers = AnsweredBefore()
    summary = f"Juntado {describe(movement)} con su línea del extracto."
    joined = _answered_first(
        partial(
            store.join_by_hand,
            movement_id,
            _stored(store, line),
            summary=summary,
            changed_at=now,
            redirect=on_removal(answers),
        ),
        answers,
        ai,
    )
    if joined == "no_movement":  # deleted between the read and the write
        raise NoSuchMovement("Ese movimiento no existe.")
    if joined == "no_line":
        raise NoSuchLine("Esa línea del extracto no existe.")
    if isinstance(joined, str):
        raise CannotJoin(_NOT_JOINED[joined])
    return Change(change_id=joined, summary=summary)


def _stored(store: Store, line: dict[str, Any]) -> dict[str, Any]:
    """A stored line as an upload takes it, with its id. Stored, the text is trimmed:
    it is read as the bank wrote it, bar a card's number."""
    read = ReadLine(
        **{k: line[k] for k in ReadLine.__dataclass_fields__ if k != "raw_text"},
        raw_text=line["text"],
    )
    return _line(store, line["bank"], line["account_id"], read, line["card_id"]) | {
        "id": line["id"],
        "account_id": line["account_id"],
    }


def _answered_first[T](
    run: Callable[..., T], answers: AnsweredBefore, ai: AI | None
) -> T:
    """run, a write that holds the store's lock, with the AI's answers to what it asks
    learnt before: awaited under the lock, the AI would have a notice captured meanwhile
    refused. Dry runs learn its questions, the AI is asked with no lock held, and run
    runs on the answers. Expenses first: a payment's question names the expenses it may
    pay back, with their categories."""
    if ai is not None:
        run(dry_run=True)
        answers.ask(ai, refunds=False)
        run(dry_run=True)
        answers.ask(ai)
    return run()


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


def _spent(store: Store, months: list[str]) -> dict[tuple[str, str], int]:
    """What each expense category spent in each of the months."""
    return {
        (month, spent["category"]): spent["spent_cents"]
        for month in months
        for spent in store.spent_by_category(month)
    }


def _changed(
    store: Store, months: list[str], before: dict[tuple[str, str], int]
) -> list[CategoryChanged]:
    """What changed since before, and the caps it went past."""
    changed = []
    for (month, category), after in sorted(_spent(store, months).items()):
        was = before.get((month, category), 0)
        if after == was:
            continue
        cap = store.caps(month).get(category)
        changed.append(
            CategoryChanged(
                month=month,
                category=category,
                before_cents=was,
                after_cents=after,
                over_cap_cents=after - cap
                if cap is not None and was <= cap < after
                else None,
            )
        )
    return changed


def _stretches(store: Store, account_id: int) -> Counter[tuple[str, str]]:
    """The account's missing stretches as (after, before) days, counted: two gaps can
    share their days."""
    return Counter(
        (s["after"], s["before"]) for s in store.missing_stretches(account_id)
    )


def _written(day: str) -> str:
    """'2026-11-04' as the owner reads it: '04/11/2026'."""
    return date.fromisoformat(day).strftime("%d/%m/%Y")


def _summary(file_name: str, account: str, counted: LinesCounted) -> str:
    def count(n: int, one: str, many: str) -> str:
        return f"{n} {one if n == 1 else many}"

    already = counted.already_uploaded
    return (
        f"Subido {file_name} a {account}: "
        f"{count(counted.read, 'línea leída', 'líneas leídas')}, "
        f"{count(already, 'ya subida', 'ya subidas') + ', ' if already else ''}"
        f"{count(counted.joined, 'juntada', 'juntadas')}"
        f"{f' ({counted.corrected} con el importe corregido)' if counted.corrected else ''}"
        " y "
        f"{count(len(counted.created), 'movimiento nuevo', 'movimientos nuevos')}."
    )
