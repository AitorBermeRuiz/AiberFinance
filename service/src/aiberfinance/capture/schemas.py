"""The capture area's request and response models: what its endpoints take and give."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from aiberfinance.movements.schemas import Movement
from aiberfinance.recurring.recurring import Frequency
from aiberfinance.shared.bounds import Id, PositiveCents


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


class Notice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Literal["openbank", "caixabank"]
    # A notice's text, or the HTML body of a CaixaBank email: about 15,000 characters.
    raw_text: str = Field(min_length=1, max_length=100_000)
    received_at: datetime | None = None  # when it arrived; now when missing


class Cash(BaseModel):
    """A cash expense from the iOS Shortcut: what was paid and what for."""

    model_config = ConfigDict(extra="forbid")

    amount_cents: PositiveCents
    memo: str | None = Field(default=None, max_length=500)


class CaptureAnswer(BaseModel):
    status: Literal["created", "advance_notice", "duplicate", "ignored"]
    movement_id: int | None = None


class SameAsQuestion(BaseModel):
    notice: Movement
    entered: Movement  # by hand, with "+"


class SameAsAnswer(BaseModel):
    """The hand entry of the question the owner answers, as the card showed it: the
    notice's other one may have changed since."""

    model_config = ConfigDict(extra="forbid")

    entered: Id
