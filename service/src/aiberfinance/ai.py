"""The external AI, behind one port: each use asks it one question, and every use has a
fallback when it does not answer."""

import dataclasses
import logging
import re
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


class AI(Protocol):
    def classify_expense(self, question: ExpenseQuestion) -> str | None:
        """The name of one of the question's categories, or None."""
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
    future = _calls.submit(ai.classify_expense, _without_long_numbers(question))
    try:
        answer = future.result(timeout=DEADLINE_SECONDS)
    except Exception as error:  # any failure of the adapter, never the capture's
        # Not done: the deadline passed. A thread cannot be killed: a hung call is left
        # to finish on its own. Done: the adapter raised, maybe a TimeoutError too.
        if not future.done():
            future.cancel()
            _failed(f"no answer within {DEADLINE_SECONDS} s")
        # An AIUnavailable's text is the adapter's own; any other error's could hold
        # what was sent.
        if isinstance(error, AIUnavailable):
            _failed(str(error))
        # An API error's HTTP status tells a bad key (401) from a bad model (404).
        status = getattr(error, "status_code", None)
        _failed(f"{type(error).__name__} {status}" if status else type(error).__name__)
    if answer is None or answer in {name for name, _ in question.categories}:
        return answer
    _failed("an answer that is not an expense category")


def _without_long_numbers(question: ExpenseQuestion) -> ExpenseQuestion:
    def masked(text: str | None) -> str | None:
        return text and _LONG_NUMBER.sub("####", text)

    return dataclasses.replace(
        question,
        merchant=masked(question.merchant),
        memo=masked(question.memo),
        contact=masked(question.contact),
    )


def _failed(kind: str) -> NoReturn:
    # Never the question's texts nor the answer: the log is not the store.
    _log.warning("The AI failed to classify an expense: %s; it falls back.", kind)
    raise AIUnavailable(kind)
