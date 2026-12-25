"""An advance notice that matches no recurring payment asks in the Inbox whether it
repeats: the owner adds the payment or ignores the notice. Neither makes a movement."""

from datetime import date, datetime, timedelta

from aiberfinance.ai.port import AI
from aiberfinance.capture.schemas import AdvanceNoticeAnswer, AdvanceNoticeQuestion
from aiberfinance.changes.schemas import Change
from aiberfinance.movements.movements import euros
from aiberfinance.recurring.recurring import mark_rule, matching_payment
from aiberfinance.rules.schemas import NewRule, RuleChange
from aiberfinance.store import Store

# How long after the announced day a notice still asks: by then its charge has come or not.
_ASKS_FOR_DAYS = 5


class NoSuchAdvanceNotice(Exception):
    pass


class NoAdvanceNoticeQuestion(Exception):
    pass


def advance_notice_questions(store: Store, today: date) -> list[AdvanceNoticeQuestion]:
    """The notices that still ask today. One past its days stays in the store, and still
    sets the expected payment of a recurring payment it comes to match."""
    oldest_day = (today - timedelta(days=_ASKS_FOR_DAYS)).isoformat()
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
        if notice["due_date"] > oldest_day
        and matching_payment(notice["issuer"], rows) is None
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
    question = _question(store, notice_id, now.date())
    return mark_rule(
        store,
        question.issuer,
        NewRule(match_text=question.issuer, category=answer.category),
        answer.frequency,
        question.due_date,
        question.amount_cents,
        question.bank,
        now,
        ai,
    )


def ignore_advance_notice(store: Store, notice_id: int, now: datetime) -> Change:
    """The notice counts in nothing until its charge arrives with the statement."""
    question = _question(store, notice_id, now.date())
    summary = (
        f"Ignorado el aviso de {euros(question.amount_cents)} de {question.issuer}."
    )
    change_id = store.ignore_advance_notice(notice_id, summary=summary, changed_at=now)
    if change_id is None:  # ignored between the read and the write
        raise NoAdvanceNoticeQuestion(_ANSWERED)
    return Change(change_id=change_id, summary=summary)


_ANSWERED = "Ese aviso ya no pregunta nada."


def _question(store: Store, notice_id: int, today: date) -> AdvanceNoticeQuestion:
    if store.advance_notice(notice_id) is None:
        raise NoSuchAdvanceNotice("Ese aviso no existe.")
    for question in advance_notice_questions(store, today):
        if question.id == notice_id:
            return question
    raise NoAdvanceNoticeQuestion(_ANSWERED)
