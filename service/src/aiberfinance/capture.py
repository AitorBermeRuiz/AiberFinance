"""Capture: a bank notice, as raw text, becomes a movement."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from aiberfinance.notice_reader import read_notice
from aiberfinance.store import Store
from aiberfinance.trimming import trim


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
        return IGNORED  # CaixaBank emails are read in a later ticket
    parsed = read_notice(notice.raw_text, notice.received_at or now)
    if parsed is None:
        return IGNORED  # not a movement
    if parsed.card_last4 is None:
        card_id, account_id = None, store.bank_account(notice.source)
    else:
        card = store.card_by_last4(notice.source, parsed.card_last4)
        card_id, account_id = card or (None, None)
    if account_id is None:
        return IGNORED  # not one account or card of ours: the statement brings it later
    # No rule, memory or AI yet: the proposal falls through to Otros or Otros ingresos.
    movement_id = store.add_movement(
        account_id=account_id,
        card_id=card_id,
        day=parsed.date,
        time=parsed.time,
        amount_cents=parsed.amount_cents,
        source="captured",
        merchant=_trimmed(parsed.merchant),
        contact=_trimmed(parsed.contact),
        memo=_trimmed(parsed.memo),
        category="Otros" if parsed.amount_cents < 0 else "Otros ingresos",
        status="pending",
        created_at=now,
    )
    return CaptureAnswer(status="created", movement_id=movement_id)


def _trimmed(text: str | None) -> str | None:
    """The text trimmed, or None when nothing is left of it."""
    return trim(text or "") or None
