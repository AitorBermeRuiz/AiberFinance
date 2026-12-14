"""The external AI, behind one port: each use asks it one question, and every use has a
fallback when it does not answer."""

import dataclasses
import logging
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from typing import NoReturn, Protocol

# How long capture waits for an answer before it falls back.
DEADLINE_SECONDS = 5.0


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


class AI(Protocol):
    def classify_expense(self, question: ExpenseQuestion) -> str | None:
        """The name of one of the question's categories, or None."""
        ...

    def propose_refund(self, question: RefundQuestion) -> list[tuple[int, int]] | None:
        """The (expense id, cents) the payment pays back; [] when it is not a refund,
        None when it does not know."""
        ...


class AIUnavailable(Exception):
    """The AI failed: it raised, did not answer in time or answered nonsense."""


# Groups of four digits in a row (a card number, an IBAN) and any other run of four or
# more digits, but a lone year, 1900 to 2099.
# shortcut: a lone four-digit group that looks like a year leaves (a card's last four
# digits written alone); mask the owner's own cards' digits if that ever matters.
_LONG_NUMBER = re.compile(
    r"(?<!\d)\d{4}(?:[ ./-]\d{4})+(?!\d)|(?<!\d)(?!(?:19|20)\d\d(?!\d))\d{4,}"
)
_calls = ThreadPoolExecutor(thread_name_prefix="ai")
_log = logging.getLogger(__name__)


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
    use = "classify an expense"
    answer = _ask(use, ai.classify_expense, asked)
    if answer is None or answer in {name for name, _ in question.categories}:
        return answer
    _failed(use, "an answer that is not an expense category")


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
    use = "propose a refund"
    answer = _ask(use, ai.propose_refund, asked)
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
    _failed(use, "parts that do not fit the payment and its expenses")


def _ask[Q, A](use: str, call: Callable[[Q], A], question: Q) -> A:
    """The adapter's answer within the deadline. Raises AIUnavailable, after a warning,
    when it fails or does not answer in time."""
    future = _calls.submit(call, question)
    try:
        return future.result(timeout=DEADLINE_SECONDS)
    except Exception as error:  # any failure of the adapter, never the capture's
        # Not done: the deadline passed. A thread cannot be killed: a hung call is left
        # to finish on its own. Done: the adapter raised, maybe a TimeoutError too.
        if not future.done():
            future.cancel()
            _failed(use, f"no answer within {DEADLINE_SECONDS} s")
        # An AIUnavailable's text is the adapter's own; any other error's could hold
        # what was sent.
        if isinstance(error, AIUnavailable):
            _failed(use, str(error))
        # An API error's HTTP status tells a bad key (401) from a bad model (404).
        status = getattr(error, "status_code", None)
        kind = f"{type(error).__name__} {status}" if status else type(error).__name__
        _failed(use, kind)


def _masked(text: str | None) -> str | None:
    return text and _LONG_NUMBER.sub("####", text)


def _failed(use: str, kind: str) -> NoReturn:
    # Never the question's texts nor the answer: the log is not the store.
    _log.warning("The AI failed to %s: %s; it falls back.", use, kind)
    raise AIUnavailable(kind)
