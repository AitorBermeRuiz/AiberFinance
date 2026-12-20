"""Movements: each one as a screen reads it."""

from datetime import date, datetime
from functools import partial
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from aiberfinance.ai.port import AI
from aiberfinance.assets.assets import asset_problem
from aiberfinance.changes.schemas import Change
from aiberfinance.rules.incoming_payments import propose_incoming_payment
from aiberfinance.rules.proposals import Proposal, propose_expense, reason
from aiberfinance.shared.bounds import Cents
from aiberfinance.shared.trimming import trimmed
from aiberfinance.store import Store
from aiberfinance.store.changes import Claims
from aiberfinance.store.refund_rules import (
    pay_back_waiting,
    payment_arrived,
    redirect_refunds,
    revisit_claims,
)
from aiberfinance.store.removals import Redirect


class Split(BaseModel):
    amount_cents: int
    kind: str
    category: str | None  # none for a refund: it counts in its expense's
    refund_of: int | None  # a refund's expense
    # An income's: what paid it. Only an income in Rentas has one: the others say nothing.
    asset: str | None = Field(default=None, exclude_if=lambda asset: asset is None)


class Alternative(BaseModel):
    category: str


class AlternativePart(BaseModel):
    amount_cents: int
    refund_of: int | None  # the expense it pays back
    category: str | None  # else, its income category


class SplitAlternative(BaseModel):
    parts: list[AlternativePart]


class MovementProposal(BaseModel):
    """What the code, or else the AI, proposed, as proposed: the owner's choice is in
    the splits."""

    basis: str
    reason: str  # one Spanish sentence
    # The AI's, when it differs: an expense's category, or the parts of money in.
    alternative: Alternative | SplitAlternative | None


class Transfer(BaseModel):
    pair_id: int  # the other side
    other_account: str
    direction: Literal["out", "in"]  # this side's: money out of or into its account
    side: Literal["captured", "created"]  # created by the app, as ADR 0003 says


class Movement(BaseModel):
    id: int
    account: str
    card: str | None  # the card's name; its last four digits never leave the store
    date: str
    time: str | None
    amount_cents: int
    # The notice's amount, when joining its statement line corrected it to amount_cents.
    notice_amount_cents: int | None
    merchant: str | None
    contact: str | None
    memo: str | None
    status: str
    note: str | None  # the owner's, when choosing
    splits: list[Split]  # none for a transfer side
    transfer: Transfer | None
    proposal: MovementProposal | None  # none for history entered without one
    # An expense's: what its refunds pay back, pending ones too, and what is left.
    refunded_cents: int | None
    remaining_cents: int | None
    # An expense marked expected refund: the amount expected back, kept once collected,
    # and what of it is still owed.
    expected_refund_cents: int | None
    owed_cents: int | None
    reconciled: bool  # a statement line has joined it
    recurring: bool  # an expense a recurring payment's rule classifies (the ↻ mark)
    display_name: str | None  # the owner's name for the merchant, from its rule

    @classmethod
    def from_store(cls, row: dict[str, Any]) -> "Movement":
        proposed = row["proposal"]
        if proposed is not None:
            alternative: Alternative | SplitAlternative | None = None
            if proposed["alternative"]:
                alternative = Alternative(category=proposed["alternative"])
            elif proposed["ai_parts"]:
                alternative = SplitAlternative(parts=proposed["ai_parts"])
            proposed = MovementProposal(
                basis=proposed["basis"],
                reason=reason(
                    proposed["basis"],
                    proposed["category"],
                    row["merchant"],
                    row["memo"],
                    proposed["refund_of"],
                    proposed["refund_merchant"],
                    proposed["other_account"],
                ),
                alternative=alternative,
            )
        refunded = row["refunded_cents"]
        remaining = None if refunded is None else -row["amount_cents"] - refunded
        return cls.model_validate(
            row | {"proposal": proposed, "remaining_cents": remaining}
        )


class StatementLineRef(BaseModel):
    """The line of the bank's statement joined to a movement."""

    text: str
    booking_date: str
    value_date: str | None


class Refund(BaseModel):
    """A payment received that pays back part of an expense."""

    movement_id: int
    date: str
    amount_cents: int
    who: str | None  # its contact or memo


class MovementDetail(Movement):
    statement_line: StatementLineRef | None
    refunds: list[Refund]  # on an expense: what paid it back, pending ones too


class NoSuchMovement(Exception):
    pass


class InvalidEntry(Exception):
    pass


class CannotDelete(Exception):
    pass


class HandEntry(BaseModel):
    """What the owner types with "+". A chosen category confirms it; without one it
    waits in the inbox with a proposal."""

    model_config = ConfigDict(extra="forbid")

    account: str
    amount_cents: Cents
    date: date
    memo: str | None = Field(default=None, max_length=500)
    category: str | None = None
    asset: str | None = None  # of income in Rentas: what paid it


def read_movement(store: Store, movement_id: int) -> Movement:
    movement = store.movement(movement_id)
    if movement is None:
        raise NoSuchMovement("Ese movimiento no existe.")
    return Movement.from_store(movement)


def read_movement_detail(store: Store, movement_id: int) -> MovementDetail:
    movement = read_movement(store, movement_id)
    return MovementDetail.model_validate(
        movement.model_dump()
        | {
            "statement_line": store.statement_line_of(movement_id),
            "refunds": store.refunds_of(movement_id),
        }
    )


def find_movements(
    store: Store,
    *,
    month: str | None,
    account: str | None,
    category: str | None,
    status: str | None,
    text: str | None,
) -> list[Movement]:
    """The movements that meet every filter given, newest first."""
    return [
        Movement.from_store(row)
        for row in store.find_movements(
            month=month, account=account, category=category, status=status, text=text
        )
    ]


def propose_again(store: Store, payment: dict[str, Any], *, ai: AI | None) -> Proposal:
    return propose_incoming_payment(
        store,
        day=date.fromisoformat(payment["date"]),
        time=payment["time"],
        amount_cents=payment["amount_cents"],
        memo=payment["memo"],
        contact=payment["contact"],
        ai=ai,
        # A received transfer's notice names no one, as capture proposes it.
        received_transfer_in=payment["account_id"]
        if payment["source"] == "captured"
        and not (payment["merchant"] or payment["contact"] or payment["memo"])
        else None,
    )


def on_claim(ai: AI | None) -> Claims:
    return partial(revisit_claims, propose=partial(propose_again, ai=ai))


def on_removal(ai: AI | None) -> Redirect:
    # shortcut: AI asked under the write lock: a notice captured meanwhile can be refused.
    return partial(redirect_refunds, propose=partial(propose_again, ai=ai))


def on_arrival(
    who: str | None,
    amount_cents: int,
    day: date,
    category: str | None,
    now: datetime,
    ai: AI | None,
) -> partial[int | None]:
    if amount_cents >= 0:
        return partial(
            payment_arrived, propose=partial(propose_again, ai=ai), changed_at=now
        )

    return partial(
        pay_back_waiting,
        propose=partial(propose_again, ai=ai),
        expense=described(who, amount_cents, day, [category]),
        changed_at=now,
    )


def enter_movement(
    store: Store, entry: HandEntry, now: datetime, ai: AI | None = None
) -> Movement:
    if entry.amount_cents == 0:
        raise InvalidEntry("El importe no puede ser cero.")
    account = next((a for a in store.accounts() if a["name"] == entry.account), None)
    if account is None:
        raise InvalidEntry(f"No hay ninguna cuenta «{entry.account}».")
    if account["kind"] == "investments":
        raise InvalidEntry(
            "En Inversiones no se apunta a mano: lo que entra y sale son traspasos."
        )
    if entry.asset is not None and not entry.category:
        raise InvalidEntry("Un origen solo se da con la categoría Rentas.")
    if entry.category and (wrong := asset_problem(entry.category, entry.asset)):
        raise InvalidEntry(wrong)
    asset_id = None
    if entry.asset is not None:
        asset_id = next(
            (a["id"] for a in store.assets() if a["name"] == entry.asset), None
        )
        if asset_id is None:
            raise InvalidEntry(f"No hay ningún origen «{entry.asset}».")
    memo = trimmed(entry.memo)
    category: str | None
    basis: str | None = None
    refund_of: int | None = None
    parts: list[tuple[int | None, int]] | None = None
    alternative: str | None = None
    ai_parts: list[tuple[int | None, int]] | None = None
    if entry.category:  # chosen: no proposal to work out
        category, status = entry.category, "confirmed"
    else:
        proposal = (
            propose_expense(
                store,
                merchant=None,
                memo=memo,
                cost_cents=-entry.amount_cents,
                day=entry.date,
                ai=ai,
            )
            if entry.amount_cents < 0
            else propose_incoming_payment(
                store, day=entry.date, amount_cents=entry.amount_cents, memo=memo, ai=ai
            )
        )
        category, refund_of, parts, basis, alternative, ai_parts = (
            proposal.category,
            proposal.refund_of,
            proposal.parts,
            proposal.basis,
            proposal.ai,
            proposal.ai_parts,
        )
        status = "pending"
    try:
        movement_id = store.add_movement(
            account_id=account["id"],
            card_id=None,
            day=entry.date,
            time=None,
            amount_cents=entry.amount_cents,
            source="manual",
            memo=memo,
            category=category,
            refund_of=refund_of,
            parts=parts,
            basis=basis,
            asset_id=asset_id,
            ai=alternative,
            ai_parts=ai_parts,
            status=status,
            created_at=now,
            then=on_arrival(memo, entry.amount_cents, entry.date, category, now, ai),
        )
    except LookupError:
        kind = "gasto" if entry.amount_cents < 0 else "ingreso"
        raise InvalidEntry(
            f"No hay ninguna categoría de {kind} «{entry.category}»."
        ) from None
    return read_movement(store, movement_id)


def delete_movement(
    store: Store, movement_id: int, now: datetime, ai: AI | None = None
) -> Change:
    """For a movement that never existed: it stops counting, and undo puts it back."""
    deleted = read_movement(store, movement_id)
    if deleted.transfer and deleted.transfer.side == "created":
        raise CannotDelete(
            "Ese lado del traspaso lo creó la app: se borra con su pareja."
        )
    summary = f"Borrado {describe(deleted)}."
    change_id = store.delete(
        movement_id, summary=summary, changed_at=now, redirect=on_removal(ai)
    )
    if change_id is None:  # deleted between the read and the delete
        raise NoSuchMovement("Ese movimiento no existe.")
    return Change(change_id=change_id, summary=summary)


def describe(movement: Movement) -> str:
    """'SUPERMERCADO EJEMPLO ES 12,40 € del 03/11 en Otros'"""
    return described(
        # A hand entry has only its memo to say what it was.
        movement.merchant or movement.contact or movement.memo,
        movement.amount_cents,
        date.fromisoformat(movement.date),
        [f"Traspaso con {movement.transfer.other_account}"]
        if movement.transfer
        else [s.category for s in movement.splits],
    )


def described(
    who: str | None, amount_cents: int, day: date, categories: list[str | None]
) -> str:
    """describe's sentence from its parts, for a movement not stored yet."""
    if who is None:  # a transfer says neither who nor what
        who = "Sin comercio" if amount_cents < 0 else "Sin contacto"
    named = ", ".join(category or "Reembolso" for category in categories)
    return f"{who} {euros(abs(amount_cents))} del {day.strftime('%d/%m')} en {named}"


def euros(cents: int) -> str:
    """123456 -> '1.234,56 €', without passing through a float."""
    sign, cents = ("-", -cents) if cents < 0 else ("", cents)
    return sign + f"{cents // 100:,}".replace(",", ".") + f",{cents % 100:02d} €"
