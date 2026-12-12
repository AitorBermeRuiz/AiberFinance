"""The external AI, behind one port: each use asks it one question, and every use has a
fallback when it does not answer."""

from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as NoAnswerInTime
from dataclasses import dataclass
from datetime import date
from typing import Protocol

# How long capture waits for an answer before it falls back.
DEADLINE_SECONDS = 2.0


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


_calls = ThreadPoolExecutor(thread_name_prefix="ai")


def ask_expense_category(ai: AI | None, question: ExpenseQuestion) -> str | None:
    """The AI's category for the expense; None when there is no AI, or it fails, does
    not answer in time or answers a name that is not one of the categories."""
    if ai is None:
        return None
    future = _calls.submit(ai.classify_expense, question)
    try:
        answer = future.result(timeout=DEADLINE_SECONDS)
    except NoAnswerInTime:
        # A thread cannot be killed: a hung call is left to finish on its own.
        future.cancel()
        return None
    except Exception:
        return None  # any failure of the adapter falls back, never fails the capture
    names = {name for name, _ in question.categories}
    return answer if answer in names else None
