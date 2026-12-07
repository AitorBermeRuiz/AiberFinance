"""Capture: a bank notice, as raw text, becomes a movement."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from aiberfinance.notice_reader import CardPurchase, read_notice
from aiberfinance.store import Store


class Notice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Literal["openbank", "caixabank"]
    raw_text: str = Field(min_length=1, max_length=2000)
    received_at: datetime | None = None  # when it arrived; now when missing


class CaptureAnswer(BaseModel):
    status: Literal["created", "ignored"]
    movement_id: int | None = None


IGNORED = CaptureAnswer(status="ignored")


def capture_notice(store: Store, notice: Notice, now: datetime) -> CaptureAnswer:
    if notice.source != "openbank":
        return IGNORED  # CaixaBank emails are read in a later milestone
    parsed = read_notice(notice.raw_text, notice.received_at or now)
    if not isinstance(parsed, CardPurchase):
        return IGNORED  # a received Bizum becomes a movement in milestone 2
    # shortcut: the account comes from the card; the received Bizum carries no card,
    # so milestone 2 needs a way from the notice's source to its account.
    card = store.card_by_last4(parsed.card_last4)
    if card is None:
        return IGNORED  # the statement brings it later
    card_id, account_id = card
    # No rule, memory or AI yet: proposing an expense falls through to Otros, pending.
    movement_id = store.add_expense(
        account_id=account_id,
        card_id=card_id,
        day=parsed.date,
        time=parsed.time,
        amount_cents=parsed.amount_cents,
        source="captured",
        merchant=parsed.merchant,
        category="Otros",
        status="pending",
        created_at=now,
    )
    return CaptureAnswer(status="created", movement_id=movement_id)
