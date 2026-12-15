"""Capture: a bank notice, as raw text, becomes a movement."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from aiberfinance.ai import AI
from aiberfinance.bounds import PositiveCents
from aiberfinance.incoming_payments import propose_incoming_payment
from aiberfinance.movements import on_arrival
from aiberfinance.notice_reader import read_email, read_notice
from aiberfinance.proposals import propose_expense
from aiberfinance.store import Store
from aiberfinance.trimming import trimmed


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
    status: Literal["created", "ignored"]
    movement_id: int | None = None


IGNORED = CaptureAnswer(status="ignored")


def capture_notice(
    store: Store, notice: Notice, now: datetime, ai: AI | None = None
) -> CaptureAnswer:
    read = read_notice if notice.source == "openbank" else read_email
    parsed = read(notice.raw_text, notice.received_at or now)
    if parsed is None:
        return IGNORED  # not a movement
    if parsed.card_last4 is None:
        card_id, account_id = None, store.bank_account(notice.source)
    else:
        card = store.card_by_last4(notice.source, parsed.card_last4)
        card_id, account_id = card or (None, None)
    if account_id is None:
        return IGNORED  # not one account or card of ours: the statement brings it later
    merchant, memo = trimmed(parsed.merchant), trimmed(parsed.memo)
    contact = trimmed(parsed.contact)
    # A transfer's notice, made or received, is Openbank's that names no one, or
    # CaixaBank's: its memo and name are the owner's own words.
    # shortcut: every CaixaBank email read is a transfer made; once the reader reads
    # another kind, it has to say which kind it read.
    names_no_one = not (merchant or contact or memo)
    transfer_notice = names_no_one or notice.source == "caixabank"
    if parsed.card_last4 is None and transfer_notice:  # no side is created with a card
        joined = store.join_created_side(
            account_id=account_id,
            day=parsed.date,
            time=parsed.time,
            amount_cents=parsed.amount_cents,
            contact=contact,
            memo=memo,
            summary="Juntado el aviso con el lado del traspaso que creó la app.",
            changed_at=now,
        )
        if joined is not None:
            return CaptureAnswer(status="created", movement_id=joined)
    proposal = (
        propose_expense(
            store,
            merchant=merchant,
            memo=memo,
            cost_cents=-parsed.amount_cents,
            day=parsed.date,
            time=parsed.time,
            contact=contact,
            ai=ai,
        )
        if parsed.amount_cents < 0
        else propose_incoming_payment(
            store,
            day=parsed.date,
            amount_cents=parsed.amount_cents,
            time=parsed.time,
            memo=memo,
            contact=contact,
            ai=ai,
            received_transfer_in=account_id if names_no_one else None,
        )
    )
    movement_id = store.add_movement(
        account_id=account_id,
        card_id=card_id,
        day=parsed.date,
        time=parsed.time,
        amount_cents=parsed.amount_cents,
        source="captured",
        merchant=merchant,
        contact=contact,
        memo=memo,
        category=proposal.category,
        refund_of=proposal.refund_of,
        parts=proposal.parts,
        basis=proposal.basis,
        rule_id=proposal.rule_id,
        asset_id=proposal.asset_id,
        ai=proposal.ai,
        ai_parts=proposal.ai_parts,
        other_account_id=proposal.other_account_id,
        # A rule's proposal that is not 'rule' still needs the owner: it waits.
        status="confirmed" if proposal.basis == "rule" else "pending",
        created_at=now,
        then=on_arrival(
            merchant or contact or memo,
            parsed.amount_cents,
            parsed.date,
            proposal.category,
            now,
            ai,
        ),
    )
    return CaptureAnswer(status="created", movement_id=movement_id)


def capture_cash(
    store: Store, cash: Cash, now: datetime, ai: AI | None = None
) -> CaptureAnswer:
    """A pending expense in the cash account, dated now: typed while paying."""
    # Unpacking fails loudly unless there is exactly one: no statement would bring a
    # lost cash expense back.
    (account_id,) = [a["id"] for a in store.accounts() if a["kind"] == "cash"]
    memo = trimmed(cash.memo)
    proposal = propose_expense(
        store,
        merchant=None,
        memo=memo,
        cost_cents=cash.amount_cents,
        day=now.date(),
        time=now.strftime("%H:%M"),
        ai=ai,
    )
    movement_id = store.add_movement(
        account_id=account_id,
        card_id=None,
        day=now.date(),
        time=now.strftime("%H:%M"),
        amount_cents=-cash.amount_cents,
        source="manual",  # typed by the owner: rules on bank text do not apply
        memo=memo,
        category=proposal.category,
        basis=proposal.basis,
        ai=proposal.ai,
        status="pending",
        created_at=now,
        then=on_arrival(
            memo, -cash.amount_cents, now.date(), proposal.category, now, ai
        ),
    )
    return CaptureAnswer(status="created", movement_id=movement_id)
