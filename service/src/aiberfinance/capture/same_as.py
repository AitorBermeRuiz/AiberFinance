"""Is it the one you entered? A notice and a hand entry that could be the same are
asked about, whichever arrives second, so a second real payment is not swallowed."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from aiberfinance.changes.schemas import Change
from aiberfinance.movements.movements import describe, read_movement
from aiberfinance.movements.schemas import Movement
from aiberfinance.shared.bounds import Id
from aiberfinance.store import Store


class SameAsQuestion(BaseModel):
    notice: Movement
    entered: Movement  # by hand, with "+"


class SameAsAnswer(BaseModel):
    """The hand entry of the question the owner answers, as the card showed it: the
    notice's other one may have changed since."""

    model_config = ConfigDict(extra="forbid")

    entered: Id


class NoQuestion(Exception):
    pass


class CannotJoin(Exception):
    pass


NO_QUESTION = "Ese movimiento no tiene ninguna pregunta de si es el apuntado."


def same_as_questions(store: Store) -> list[SameAsQuestion]:
    return [
        SameAsQuestion(
            notice=read_movement(store, notice), entered=read_movement(store, entered)
        )
        for notice, entered in store.same_as_questions()
    ]


def same_as(
    store: Store, notice_id: int, answer: SameAsAnswer, now: datetime
) -> Change:
    """The notice and the hand entry are one movement: they are joined."""
    question = _question(store, notice_id, answer.entered)
    summary = f"Juntado el aviso con {describe(question.entered)}."
    change_id = store.join_entered(
        question.notice.id, question.entered.id, summary=summary, changed_at=now
    )
    if change_id is None:
        raise NoQuestion(NO_QUESTION)
    if change_id == "over_refunded":
        raise CannotJoin(
            "No se pueden juntar: sus reembolsos pagarían más de lo que costó."
        )
    return Change(change_id=change_id, summary=summary)


def not_same(
    store: Store, notice_id: int, answer: SameAsAnswer, now: datetime
) -> Change:
    """They are two movements: both are kept, and the question is not asked again."""
    question = _question(store, notice_id, answer.entered)
    summary = f"Son dos: {describe(question.notice)} y {describe(question.entered)}."
    change_id = store.remember_they_are_two(
        question.notice.id, question.entered.id, summary=summary, changed_at=now
    )
    if change_id is None:
        raise NoQuestion(NO_QUESTION)
    return Change(change_id=change_id, summary=summary)


def _question(store: Store, notice_id: int, entered_id: int) -> SameAsQuestion:
    """The question of exactly this notice and hand entry."""
    read_movement(store, notice_id)  # refused when there is no such movement
    for question in same_as_questions(store):
        if (question.notice.id, question.entered.id) == (notice_id, entered_id):
            return question
    raise NoQuestion(NO_QUESTION)
