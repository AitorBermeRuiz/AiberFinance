"""The external AI, behind one port: each use asks it one question, and every use has a
fallback when it does not answer."""

import dataclasses
import logging
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextvars import ContextVar, copy_context
from dataclasses import dataclass
from datetime import date
from typing import Literal, Protocol

# How long capture waits for an answer before it falls back: a phone waits for it.
DEADLINE_SECONDS = 5.0
# An upload shows its progress meanwhile, so it waits longer, and asks once more what
# failed. The slowest answers seen took 6 s; the first with a JSON schema the provider
# has not compiled lately takes longer.
UPLOAD_DEADLINE_SECONDS = 20.0
_UPLOAD_TRIES = 2
# How many of the questions noted beforehand wait for their answer at a time.
_AT_A_TIME = 4
# After this many questions in a row with no answer, the first one and a whole round, the
# AI is taken as down and the rest are not asked: each could take both tries' time.
_FAILED_IN_A_ROW = 1 + _AT_A_TIME


@dataclass(frozen=True)
class ExpenseQuestion:
    """What the AI is told of an expense: its trimmed texts, never a card, its last four
    digits or an account. cost_cents is positive; categories are the expense ones, as
    (name, description)."""

    merchant: str | None
    memo: str | None
    contact: str | None
    cost_cents: int
    date: date
    time: str | None
    categories: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class CandidateExpense:
    """An expense an incoming payment may pay back, with what it has left."""

    id: int
    merchant: str | None
    memo: str | None
    category: str
    date: date
    time: str | None
    remaining_cents: int


@dataclass(frozen=True)
class RefundQuestion:
    """What the AI is told of an incoming payment: its trimmed texts and the expenses of
    the 30 days up to it that have something left, the latest first."""

    contact: str | None
    memo: str | None
    amount_cents: int
    date: date
    time: str | None
    expenses: tuple[CandidateExpense, ...]


@dataclass(frozen=True)
class TemplateQuestion:
    """What the AI is told of a file no statement template reads: its first rows, a
    table's cells as text (a date cell written yyyy-mm-dd, a number with a point), and
    what kind of file it is. The numbers of a row's text are masked on the way out."""

    kind: Literal["csv", "xls", "html"]
    rows: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class TemplateProposal:
    """How the AI says the file is laid out: the bank it is from, the header of the
    column of each datum (booking_date, value_date, text, more_text, amount, balance;
    only booking_date, text and amount are needed), how dates and decimals are written
    (strptime's form; the decimal mark) and whether the newest line comes first."""

    bank_name: str
    columns: dict[str, str]
    date_format: str
    decimal_mark: Literal[",", "."]
    newest_first: bool


class AI(Protocol):
    def propose_statement_template(
        self, question: TemplateQuestion
    ) -> TemplateProposal | None:
        """The template of the file, or None when it cannot tell."""
        ...

    def classify_expense(self, question: ExpenseQuestion) -> str | None:
        """The name of one of the question's categories, or None."""
        ...

    def propose_refund(self, question: RefundQuestion) -> list[tuple[int, int]] | None:
        """The (expense id, cents) the payment pays back; [] when it is not a refund,
        None when it does not know."""
        ...


class AIUnavailable(Exception):
    """The AI failed: it raised, did not answer in time or answered nonsense."""


_NOT_ASKED = object()


class AnsweredBefore:
    """An AI that never keeps its caller waiting, for work that holds the store's write
    lock: it answers what the real AI was asked beforehand (ask) and takes any other
    question as one it does not know, noting it for the next ask. A dry run of the work
    notes its questions, ask puts them to the real AI with no lock held, and the work
    runs again on the answers. patient: for an upload, which gives each question more
    time than capture and a second try."""

    def __init__(self, *, patient: bool = False) -> None:
        self._seconds = UPLOAD_DEADLINE_SECONDS if patient else None
        self._tries = _UPLOAD_TRIES if patient else 1
        self._failed_in_a_row = 0
        self._answers: dict[ExpenseQuestion | RefundQuestion, object] = {}

    def classify_expense(self, question: ExpenseQuestion) -> str | None:
        return self._answer(question)  # type: ignore[return-value]

    def propose_refund(self, question: RefundQuestion) -> list[tuple[int, int]] | None:
        return self._answer(question)  # type: ignore[return-value]

    def propose_statement_template(
        self, question: TemplateQuestion
    ) -> TemplateProposal | None:
        return None  # asked with no lock held, never under one

    def ask(
        self,
        ai: AI,
        *,
        refunds: bool = True,
        told: Callable[[], None] = lambda: None,
    ) -> None:
        """Ask the real AI each question noted since; without refunds, forget the
        refund questions instead: they name expenses the AI has not classified yet.
        Of each kind the first goes alone, as its answer has the provider compile the
        kind's JSON schema, and the rest a few at a time. told is called before the
        first question and after each one is settled, to read count."""
        if not refunds:
            for question in self._noted(RefundQuestion):
                del self._answers[question]
        told()
        with ThreadPoolExecutor(_AT_A_TIME, "ai-upload") as asking:
            for kind in (ExpenseQuestion, RefundQuestion):
                noted = self._noted(kind)
                for some in (noted[:1], noted[1:]):
                    asked = {asking.submit(self._settle, ai, q): q for q in some}
                    for settled in as_completed(asked):
                        self._answers[asked[settled]] = settled.result()
                        told()

    def _noted(
        self, kind: type[ExpenseQuestion] | type[RefundQuestion]
    ) -> list[ExpenseQuestion | RefundQuestion]:
        """The questions of that kind not asked yet."""
        return [
            q
            for q, answer in self._answers.items()
            if answer is _NOT_ASKED and isinstance(q, kind)
        ]

    def _settle(self, ai: AI, question: ExpenseQuestion | RefundQuestion) -> object:
        """The AI's answer, or its last failure; a failure too, without asking, once the
        AI is taken as down."""
        if self._failed_in_a_row >= _FAILED_IN_A_ROW:
            return AIUnavailable("not asked: the ones before it had no answer")
        answer: object
        try:
            if isinstance(question, ExpenseQuestion):
                answer = _insisting(
                    _EXPENSE,
                    lambda: _expense_category(ai, question, self._seconds),
                    self._tries,
                )
            else:
                answer = _insisting(
                    _REFUND, lambda: _refund(ai, question, self._seconds), self._tries
                )
        except AIUnavailable as failed:
            self._failed_in_a_row += 1
            if self._failed_in_a_row == _FAILED_IN_A_ROW:
                _log.warning(
                    "The AI failed %s questions in a row: it is not asked the rest.",
                    _FAILED_IN_A_ROW,
                )
            return failed
        self._failed_in_a_row = 0
        return answer

    def count(
        self, kind: type[ExpenseQuestion] | type[RefundQuestion]
    ) -> tuple[int, int, int]:
        """The questions of that kind noted, those asked, and of these the ones the AI
        failed to answer."""
        answers = [a for q, a in self._answers.items() if isinstance(q, kind)]
        asked = [a for a in answers if a is not _NOT_ASKED]
        failed = [a for a in asked if isinstance(a, AIUnavailable)]
        return len(answers), len(asked), len(failed)

    def _answer(self, question: ExpenseQuestion | RefundQuestion) -> object:
        answer = self._answers.setdefault(question, _NOT_ASKED)
        if isinstance(answer, AIUnavailable):
            raise answer
        return None if answer is _NOT_ASKED else answer


# Each use, as the log names it.
_EXPENSE = "classify an expense"
_REFUND = "propose a refund"
_TEMPLATE = "propose a statement template"
# Groups of four digits in a row (a card number, an IBAN) and any other run of four or
# more digits, but a lone year, 1900 to 2099.
# shortcut: a lone four-digit group that looks like a year leaves (a card's last four
# digits written alone); mask the owner's own cards' digits if that ever matters.
_LONG_NUMBER = re.compile(
    r"(?<!\d)\d{4}(?:[ ./-]\d{4})+(?!\d)|(?<!\d)(?!(?:19|20)\d\d(?!\d))\d{4,}"
)
# Room for a capture's call beside an upload's, and beside those given up on, which hold
# their thread until they end.
_calls = ThreadPoolExecutor(max_workers=32, thread_name_prefix="ai")
_seconds_given: ContextVar[float | None] = ContextVar("seconds_given", default=None)
_log = logging.getLogger(__name__)


def seconds_given() -> float:
    """How long the question under way is waited for: past it nobody reads the answer,
    so an adapter gives up its call then too."""
    return _seconds_given.get() or DEADLINE_SECONDS


def ask_expense_category(ai: AI | None, question: ExpenseQuestion) -> str | None:
    """The AI's category for the expense; None when there is no AI or it does not know.
    Raises AIUnavailable, after a warning in the log, when it fails, does not answer in
    time or answers a name that is not one of the categories."""
    if ai is None:
        return None
    # Texts are trimmed as stored, but a hand-written memo can still carry a card's or an
    # account's digits: none leave the service.
    asked = dataclasses.replace(
        question,
        merchant=_masked(question.merchant),
        memo=_masked(question.memo),
        contact=_masked(question.contact),
    )
    if isinstance(ai, AnsweredBefore):  # its failures were logged as it asked
        return _expense_category(ai, asked)
    return _insisting(_EXPENSE, lambda: _expense_category(ai, asked))


def _expense_category(
    ai: AI, question: ExpenseQuestion, seconds: float | None = None
) -> str | None:
    answer = _ask(ai.classify_expense, question, seconds)
    if answer is None or answer in {name for name, _ in question.categories}:
        return answer
    raise AIUnavailable("an answer that is not an expense category")


def ask_refund(ai: AI | None, question: RefundQuestion) -> list[tuple[int, int]] | None:
    """The AI's (expense id, cents) for the incoming payment, [] when it is not a
    refund; None when there is no AI or it does not know. Raises AIUnavailable, after a
    warning in the log, when it fails, does not answer in time or answers parts that do
    not fit: an expense not in the question or named twice, cents that are not positive
    or above what the expense has left, or a sum above the payment."""
    if ai is None:
        return None
    asked = dataclasses.replace(
        question,
        contact=_masked(question.contact),
        memo=_masked(question.memo),
        expenses=tuple(
            dataclasses.replace(e, merchant=_masked(e.merchant), memo=_masked(e.memo))
            for e in question.expenses
        ),
    )
    if isinstance(ai, AnsweredBefore):  # its failures were logged as it asked
        return _refund(ai, asked)
    return _insisting(_REFUND, lambda: _refund(ai, asked))


def _refund(
    ai: AI, question: RefundQuestion, seconds: float | None = None
) -> list[tuple[int, int]] | None:
    answer = _ask(ai.propose_refund, question, seconds)
    if answer is None:
        return None
    left = {e.id: e.remaining_cents for e in question.expenses}
    ids = [expense for expense, _ in answer]
    if (
        len(set(ids)) == len(ids)
        and all(e in left and 0 < cents <= left[e] for e, cents in answer)
        and sum(cents for _, cents in answer) <= question.amount_cents
    ):
        return answer
    raise AIUnavailable("parts that do not fit the payment and its expenses")


def ask_statement_template(
    ai: AI | None, question: TemplateQuestion
) -> TemplateProposal | None:
    """The AI's template for the file; None when there is no AI or it does not know.
    Asked in an upload, so with its time and its second try. Raises AIUnavailable, after
    a warning in the log, when it fails or does not answer in time. Every cell is masked first: no account number, card number or other long
    number of the file leaves the service."""
    if ai is None:
        return None
    asked = dataclasses.replace(
        question,
        rows=tuple(tuple(_masked(cell) or "" for cell in row) for row in question.rows),
    )
    return _insisting(
        _TEMPLATE,
        lambda: _ask(ai.propose_statement_template, asked, UPLOAD_DEADLINE_SECONDS),
        _UPLOAD_TRIES,
    )


def _insisting[A](use: str, ask: Callable[[], A], tries: int = 1) -> A:
    """What ask answers, tried again when it fails up to that many tries in all. Each
    failure is a warning in the log; the last one is raised."""
    for left in reversed(range(tries)):
        try:
            return ask()
        except AIUnavailable as failed:
            # Never the question's texts nor the answer: the log is not the store.
            then = "is asked again" if left else "falls back"
            _log.warning("The AI failed to %s: %s; it %s.", use, failed, then)
            if not left:
                raise
    raise AssertionError("no tries")


def _ask[Q, A](call: Callable[[Q], A], question: Q, seconds: float | None) -> A:
    """The adapter's answer within those seconds, capture's deadline when None. Raises
    AIUnavailable when it fails or does not answer in time."""
    seconds = DEADLINE_SECONDS if seconds is None else seconds
    context = copy_context()
    context.run(_seconds_given.set, seconds)
    future = _calls.submit(context.run, call, question)
    try:
        return future.result(timeout=seconds)
    except Exception as error:  # any failure of the adapter, never the capture's
        # Not done: the deadline passed. A thread cannot be killed: a hung call is left
        # to finish on its own. Done: the adapter raised, maybe a TimeoutError too.
        if not future.done():
            future.cancel()
            raise AIUnavailable(f"no answer within {seconds} s") from None
        # An AIUnavailable's text is the adapter's own; any other error's could hold
        # what was sent.
        if isinstance(error, AIUnavailable):
            raise
        # An API error's HTTP status tells a bad key (401) from a bad model (404).
        status = getattr(error, "status_code", None)
        kind = f"{type(error).__name__} {status}" if status else type(error).__name__
        raise AIUnavailable(kind) from None


def _masked(text: str | None) -> str | None:
    return text and _LONG_NUMBER.sub("####", text)
