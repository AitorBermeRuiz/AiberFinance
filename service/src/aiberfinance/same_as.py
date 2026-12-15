"""Is it the one you entered? A notice and a hand entry that could be the same are
asked about, whichever arrives second, so a second real payment is not swallowed."""

from datetime import datetime

from pydantic import BaseModel

from aiberfinance.changes import Change
from aiberfinance.movements import Movement, describe, read_movement
from aiberfinance.store import Store


class SameAsQuestion(BaseModel):
    notice: Movement
    entered: Movement  # by hand, with "+"


class NoQuestion(Exception):
    pass


NO_QUESTION = "Ese movimiento no tiene ninguna pregunta de si es el apuntado."


def same_as_questions(store: Store) -> list[SameAsQuestion]:
    return [
        SameAsQuestion(
            notice=read_movement(store, notice), entered=read_movement(store, entered)
        )
        for notice, entered in store.same_as_questions()
    ]


def same_as(store: Store, movement_id: int, now: datetime) -> Change:
    """The notice and the hand entry are one movement: they are joined."""
    question = _question(store, movement_id)
    summary = f"Juntado el aviso con {describe(question.entered)}."
    change_id = store.join_entered(
        question.notice.id, question.entered.id, summary=summary, changed_at=now
    )
    if change_id is None:
        raise NoQuestion(NO_QUESTION)
    return Change(change_id=change_id, summary=summary)


def not_same(store: Store, movement_id: int, now: datetime) -> Change:
    """They are two movements: both are kept, and the question is not asked again."""
    question = _question(store, movement_id)
    summary = f"Son dos: {describe(question.notice)} y {describe(question.entered)}."
    change_id = store.remember_they_are_two(
        question.notice.id, question.entered.id, summary=summary, changed_at=now
    )
    if change_id is None:
        raise NoQuestion(NO_QUESTION)
    return Change(change_id=change_id, summary=summary)


def _question(store: Store, movement_id: int) -> SameAsQuestion:
    """The question the movement is in, either of its two."""
    read_movement(store, movement_id)  # refused when there is no such movement
    for question in same_as_questions(store):
        if movement_id in (question.notice.id, question.entered.id):
            return question
    raise NoQuestion(NO_QUESTION)
