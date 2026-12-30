"""Movements: each one as a screen reads it."""

from datetime import date, datetime
from functools import partial
from typing import Any

from aiberfinance.ai.port import AI
from aiberfinance.assets.assets import asset_problem
from aiberfinance.changes.schemas import Change
from aiberfinance.movements.schemas import HandEntry, Movement, MovementDetail
from aiberfinance.rules.incoming_payments import propose_incoming_payment
from aiberfinance.rules.proposals import Proposal, propose_expense
from aiberfinance.shared.trimming import trimmed
from aiberfinance.store import Store
from aiberfinance.store.below_zero import keep_above_zero
from aiberfinance.store.changes import Claims, Settle
from aiberfinance.store.refund_rules import (
    pay_back_waiting,
    payment_arrived,
    redirect_refunds,
    revisit_claims,
)
from aiberfinance.store.removals import Redirect


class NoSuchMovement(Exception):
    pass


class InvalidEntry(Exception):
    pass


class CannotDelete(Exception):
    pass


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
        merchant=payment["merchant"],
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


def on_settle(ai: AI | None) -> Settle:
    # shortcut: AI asked under the write lock, as on_removal does.
    return partial(keep_above_zero, propose=partial(propose_again, ai=ai))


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
    refund_category: str | None = None
    parts: list[tuple[int | None, int]] | None = None
    alternative: str | None = None
    ai_parts: list[tuple[int | None, int]] | None = None
    ai_failed = False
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
        category, refund_of, parts, basis, alternative, ai_parts, ai_failed = (
            proposal.category,
            proposal.refund_of,
            proposal.parts,
            proposal.basis,
            proposal.ai,
            proposal.ai_parts,
            proposal.ai_failed,
        )
        refund_category = proposal.refund_category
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
            refund_category=refund_category,
            parts=parts,
            basis=basis,
            asset_id=asset_id,
            ai=alternative,
            ai_parts=ai_parts,
            ai_failed=ai_failed,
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
        movement_id,
        summary=summary,
        changed_at=now,
        redirect=on_removal(ai),
        settle=on_settle(ai),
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
        else [
            f"Reembolso de {s.category}"
            if s.kind == "refund" and s.category
            else s.category
            for s in movement.splits
        ],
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
