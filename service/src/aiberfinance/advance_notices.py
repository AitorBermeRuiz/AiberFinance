"""An advance notice that matches no recurring payment asks in the Inbox whether it
repeats: the owner adds the payment or ignores the notice. Neither makes a movement."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from aiberfinance.ai import AI
from aiberfinance.changes import Change
from aiberfinance.movements import euros
from aiberfinance.recurring import (
    Frequency,
    NewRecurring,
    add_recurring,
    matching_payment,
)
from aiberfinance.rules import RuleChange
from aiberfinance.store import Store


class AdvanceNoticeQuestion(BaseModel):
    """«<Bank> anuncia un cargo de X € de <issuer> el día N. ¿Se repite?»"""

    id: int
    bank: str  # the name of the account it was announced on
    issuer: str
    amount_cents: int  # positive: what will be charged
    due_date: str


class AdvanceNoticeAnswer(BaseModel):
    """«Sí»: what the owner chooses for the payment it adds."""

    model_config = ConfigDict(extra="forbid")

    category: str
    frequency: Frequency


class NoSuchAdvanceNotice(Exception):
    pass


class NoAdvanceNoticeQuestion(Exception):
    pass


def advance_notice_questions(store: Store) -> list[AdvanceNoticeQuestion]:
    rows = store.recurring_payments()
    return [
        AdvanceNoticeQuestion(
            id=notice["id"],
            bank=notice["account"],
            issuer=notice["issuer"],
            amount_cents=-notice["amount_cents"],
            due_date=notice["due_date"],
        )
        for notice in store.advance_notices()
        if matching_payment(notice["issuer"], rows) is None
    ]


def accept_advance_notice(
    store: Store,
    notice_id: int,
    answer: AdvanceNoticeAnswer,
    now: datetime,
    ai: AI | None,
) -> RuleChange:
    """It repeats: the payment is added, expected from the month the notice is due in
    with the announced amount and day, and the card goes (the notice now matches)."""
    question = _question(store, notice_id)
    due = date.fromisoformat(question.due_date)
    return add_recurring(
        store,
        NewRecurring(
            match_text=question.issuer,
            amount_cents=question.amount_cents,
            frequency=answer.frequency,
            month=due.month if answer.frequency == "yearly" else None,
            day=due.day,
            category=answer.category,
            account=question.bank,
        ),
        now,
        ai,
        from_month=question.due_date[:7],
    )


def ignore_advance_notice(store: Store, notice_id: int, now: datetime) -> Change:
    """The notice counts in nothing until its charge arrives with the statement."""
    question = _question(store, notice_id)
    summary = (
        f"Ignorado el aviso de {euros(question.amount_cents)} de {question.issuer}."
    )
    change_id = store.ignore_advance_notice(notice_id, summary=summary, changed_at=now)
    if change_id is None:  # ignored between the read and the write
        raise NoAdvanceNoticeQuestion(_ANSWERED)
    return Change(change_id=change_id, summary=summary)


_ANSWERED = "Ese aviso ya no pregunta nada."


def _question(store: Store, notice_id: int) -> AdvanceNoticeQuestion:
    if store.advance_notice(notice_id) is None:
        raise NoSuchAdvanceNotice("Ese aviso no existe.")
    for question in advance_notice_questions(store):
        if question.id == notice_id:
            return question
    raise NoAdvanceNoticeQuestion(_ANSWERED)
