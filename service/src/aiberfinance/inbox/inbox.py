"""The inbox: everything that waits for a tap from the owner."""

from datetime import date, datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from aiberfinance.ai.port import AI
from aiberfinance.assets.assets import asset_problem
from aiberfinance.budget.categories import CategoryRetired
from aiberfinance.capture.advance_notices import advance_notice_questions
from aiberfinance.capture.same_as import same_as_questions
from aiberfinance.capture.schemas import AdvanceNoticeQuestion, SameAsQuestion
from aiberfinance.changes.schemas import Change
from aiberfinance.movements.movements import (
    NoSuchMovement,
    describe,
    euros,
    on_claim,
    on_removal,
    read_movement,
)
from aiberfinance.movements.schemas import Movement, Split
from aiberfinance.movements.splitting import split_payment
from aiberfinance.recurring.repeat_suggestions import (
    RepeatSuggestion,
    repeat_suggestions,
)
from aiberfinance.rules.proposals import OTROS_INGRESOS
from aiberfinance.shared.bounds import Id, PositiveCents
from aiberfinance.shared.trimming import trimmed
from aiberfinance.store import Store
from aiberfinance.store.base import RENTAS


class MonthTotals(BaseModel):
    """The month's personal expenses and income, pending movements counted as proposed."""

    month: str  # 'YYYY-MM'
    expenses_cents: int
    income_cents: int


class ExpenseGroup(BaseModel):
    """An expense with the incoming payments proposed for it. The expense may be
    confirmed already: it is here for the payments that wait."""

    expense: Movement
    payments: list[Movement]


class Inbox(BaseModel):
    count: int  # things to do: the pending movements and the cards that are not one
    movements: list[Movement]  # every pending movement, oldest first
    same_as: list[SameAsQuestion]  # its two movements are not in movements
    advance_notices: list[AdvanceNoticeQuestion]  # announced charges: no movement
    repeat_suggestions: list[RepeatSuggestion]  # «¿Se repite cada mes?»: no movement
    # The view by expense: the pending movements again, grouped. A payment split among
    # several expenses waits under each; the others are what no expense holds.
    by_expense: list[ExpenseGroup]
    others: list[Movement]
    month: MonthTotals


class NotPending(Exception):
    pass


class CannotChoose(Exception):
    pass


class InvalidChoice(Exception):
    pass


class Part(BaseModel):
    """A part of an incoming payment: the refund of an expense, or income in an income
    category."""

    model_config = ConfigDict(extra="forbid")

    amount_cents: PositiveCents
    refund_of: Id | None = None
    category: str | None = None

    @model_validator(mode="after")
    def one_choice(self) -> Self:
        if (self.category is None) == (self.refund_of is None):
            raise ValueError("name a category or the expense it pays back")
        return self


class ChosenPart(Part):
    asset: str | None = None  # what paid it: its income in Rentas always has one


class SplitChoice(BaseModel):
    """What the owner chose for a movement, and why if they wish: a category of its
    direction (an income category says money in is income), or, for money in, the
    expense it pays back or the parts it is split into."""

    model_config = ConfigDict(extra="forbid")

    category: str | None = None
    refund_of: Id | None = None  # the expense it pays back
    parts: list[ChosenPart] | None = None
    asset: str | None = None  # of a category's income, as a part's is
    note: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def one_choice(self) -> Self:
        if [self.category, self.refund_of, self.parts].count(None) != 2:
            raise ValueError("choose a category, the expense it pays back or parts")
        if self.parts is not None and self.asset is not None:
            raise ValueError("an asset goes in each part, not beside them")
        return self


class Candidate(BaseModel):
    """An expense a payment can be split among, with what it has left and is owed
    besides the payment's own refunds."""

    id: int
    date: str
    time: str | None
    merchant: str | None  # its memo when it has no merchant
    remaining_cents: int
    owed_cents: int | None
    ticked: bool


class PaymentSplit(BaseModel):
    """A payment split among the ticked expenses, as the service computes it."""

    amount_cents: int
    candidates: list[Candidate]
    parts: list[Part]
    split_cents: int  # what the parts sum


class AccountChoice(BaseModel):
    """The account a movement belongs to."""

    model_config = ConfigDict(extra="forbid")

    account: str


class TransferChoice(BaseModel):
    """The other account of a transfer: the app creates the other side there."""

    model_config = ConfigDict(extra="forbid")

    account: str


class ExpectedRefund(BaseModel):
    """How much of an expense the owner expects back: a fraction of what it cost, or an
    amount. Neither clears the mark."""

    model_config = ConfigDict(extra="forbid")

    fraction: Literal["1/2", "2/3", "3/4"] | None = None
    amount_cents: PositiveCents | None = None

    @model_validator(mode="after")
    def at_most_one(self) -> Self:
        if self.fraction is not None and self.amount_cents is not None:
            raise ValueError("give a fraction or an amount, not both")
        return self


def propose_split(
    store: Store,
    movement_id: int,
    text: str | None,
    ticked: list[int],
    typed: list[str],
) -> PaymentSplit:
    """The candidates for splitting a payment and its parts among the ticked ones.
    Each typed is '<expense id>:<cents>', an amount the owner typed: it ticks its
    expense."""
    payment = read_movement(store, movement_id)
    if payment.amount_cents < 0:
        raise CannotChoose("Solo una entrada de dinero se divide en partes.")
    amounts = {int(e): int(c) for e, c in (entry.split(":") for entry in typed)}
    if len(amounts) < len(typed):  # one would be dropped without a word
        raise InvalidChoice("Un gasto no puede tener dos importes.")
    ticked = sorted(set(ticked) | amounts.keys())
    candidates = [
        Candidate(**expense, ticked=expense["id"] in ticked)
        for expense in store.split_candidates(
            movement_id,
            date.fromisoformat(payment.date),
            text,
            ticked,
            payment.amount_cents,
        )
    ]
    if set(ticked) - {candidate.id for candidate in candidates}:
        raise InvalidChoice("No hay ningún gasto con ese número.")
    parts = [
        Part(amount_cents=cents, refund_of=expense)
        if expense
        else Part(amount_cents=cents, category=OTROS_INGRESOS.category)
        for expense, cents in split_payment(
            payment.amount_cents,
            [c.model_dump() for c in candidates if c.ticked],
            amounts,
        )
    ]
    return PaymentSplit(
        amount_cents=payment.amount_cents,
        candidates=candidates,
        parts=parts,
        split_cents=sum(part.amount_cents for part in parts),
    )


def read_inbox(store: Store, month: str) -> Inbox:
    same_as = same_as_questions(store)
    advance_notices = advance_notice_questions(store)
    suggestions = repeat_suggestions(store, month)
    asked = {m.id for q in same_as for m in (q.notice, q.entered)}
    movements = [
        Movement.from_store(m)
        for m in store.pending_movements()
        if m["id"] not in asked
    ]
    expenses = {m.id: m for m in movements if m.refunded_cents is not None}
    payments: dict[int, list[Movement]] = {id: [] for id in expenses}
    others = []
    for movement in movements:
        paid = {s.refund_of for s in movement.splits if s.refund_of is not None}
        for expense_id in paid:
            if expense_id not in expenses:  # confirmed: shown for this payment
                expenses[expense_id] = read_movement(store, expense_id)
            payments.setdefault(expense_id, []).append(movement)
        if not paid and movement.id not in expenses:
            others.append(movement)
    expenses_cents, income_cents = store.month_totals(month)
    return Inbox(
        count=len(movements) + len(same_as) + len(advance_notices) + len(suggestions),
        movements=movements,
        same_as=same_as,
        advance_notices=advance_notices,
        repeat_suggestions=suggestions,
        by_expense=[
            ExpenseGroup(expense=e, payments=payments[e.id])
            for e in sorted(expenses.values(), key=lambda e: (e.date, e.time or ""))
        ],
        others=others,
        month=MonthTotals(
            month=month, expenses_cents=expenses_cents, income_cents=income_cents
        ),
    )


def confirm_movement(
    store: Store, movement_id: int, now: datetime, ai: AI | None
) -> Change:
    summary = f"Confirmado {describe(read_movement(store, movement_id))}."
    change_id = store.confirm(
        movement_id, summary=summary, changed_at=now, claims=on_claim(ai)
    )
    if change_id is None:
        raise NotPending("Ese movimiento ya está confirmado.")
    if change_id == "needs_asset":
        raise InvalidChoice(asset_problem(RENTAS, None) or "")
    return Change(change_id=change_id, summary=summary)


def choose_split(
    store: Store, movement_id: int, choice: SplitChoice, now: datetime, ai: AI | None
) -> Change:
    """Correcting confirms: the movement becomes what the owner chose, pending or
    not, all of it or, for money in, in parts that sum it. A transfer stops being one,
    and the side the app created for it goes."""
    chosen = read_movement(store, movement_id)
    if chosen.transfer and chosen.transfer.side == "created":
        raise CannotChoose(
            "Ese lado del traspaso lo creó la app: se corrige con su pareja."
        )
    parts: list[ChosenPart]
    if choice.parts is None:
        if choice.refund_of is not None and chosen.amount_cents < 0:
            raise CannotChoose("Solo una entrada de dinero puede ser un reembolso.")
        parts = [
            ChosenPart(
                amount_cents=abs(chosen.amount_cents),
                refund_of=choice.refund_of,
                category=choice.category,
                asset=choice.asset,
            )
        ]
    else:
        parts = choice.parts
        if chosen.amount_cents < 0:
            raise CannotChoose("Solo una entrada de dinero se divide en partes.")
        total = sum(part.amount_cents for part in parts)
        if total != chosen.amount_cents:
            raise InvalidChoice(
                f"Las partes suman {euros(total)} y la entrada es de "
                f"{euros(chosen.amount_cents)}."
            )
        expenses = [part.refund_of for part in parts if part.refund_of is not None]
        if len(set(expenses)) < len(expenses):
            raise InvalidChoice("Un gasto no puede estar en dos partes.")
    for part in parts:
        if wrong := asset_problem(part.category, part.asset):
            raise InvalidChoice(wrong)
    kind = "expense" if chosen.amount_cents < 0 else "income"
    undone = (
        f"; deja de ser un traspaso con {chosen.transfer.other_account}"
        if chosen.transfer
        else ""
    )
    chosen.transfer = None
    chosen.splits = [
        Split(
            amount_cents=part.amount_cents,
            kind="refund" if part.refund_of else kind,
            category=part.category,
            refund_of=part.refund_of,
        )
        for part in parts
    ]
    summary = f"Confirmado {describe(chosen)}{undone}."
    outcome = store.choose_split(
        movement_id,
        parts=[
            (part.category, part.refund_of, part.amount_cents, part.asset)
            for part in parts
        ],
        note=trimmed(choice.note),
        claims=on_claim(ai),
        summary=summary,
        changed_at=now,
    )
    if outcome == "no_movement":  # deleted between the read and the choice
        raise NoSuchMovement("Ese movimiento no existe.")
    if outcome == "transfer":  # both sides real: a created side is refused above
        raise CannotChoose("Un traspaso no se corrige: deshazlo o bórralo.")
    if isinstance(outcome, int):
        return Change(change_id=outcome, summary=summary)
    problem, index = outcome
    part = parts[index]
    if problem == "retired_category":
        raise CategoryRetired(part.category or "")
    if problem == "no_category":
        direction = "gasto" if chosen.amount_cents < 0 else "ingreso"
        raise InvalidChoice(
            f"No hay ninguna categoría de {direction} «{part.category}»."
        )
    if problem == "no_asset":
        raise InvalidChoice(f"No hay ningún origen «{part.asset}».")
    if problem == "no_expense":
        raise InvalidChoice("No hay ningún gasto con ese número.")
    assert part.refund_of is not None  # does_not_fit
    expense = next(
        e
        for e in store.split_candidates(
            movement_id,
            date.fromisoformat(chosen.date),
            None,
            [part.refund_of],
            chosen.amount_cents,
        )
        if e["id"] == part.refund_of
    )
    merchant = expense["merchant"] if choice.parts is not None else None
    raise CannotChoose(
        f"A {merchant or 'ese gasto'} le quedan "
        f"{euros(expense['remaining_cents'])} por devolver: no cabe un reembolso de "
        f"{euros(part.amount_cents)}."
    )


def move_to_account(
    store: Store, movement_id: int, choice: AccountChoice, now: datetime
) -> Change:
    """For a movement no line of its account joins because it is another account's:
    it moves as it is, as the owner has no other way to edit an account."""
    movement = read_movement(store, movement_id)
    account = next((a for a in store.accounts() if a["name"] == choice.account), None)
    if account is None:
        raise InvalidChoice(f"No hay ninguna cuenta «{choice.account}».")
    if account["name"] == movement.account:
        raise InvalidChoice(f"Ese movimiento ya es de {movement.account}.")
    summary = f"Movido a {choice.account} {describe(movement)}."
    outcome = store.move_to_account(
        movement_id, account_id=account["id"], summary=summary, changed_at=now
    )
    if outcome == "no_movement":  # deleted between the read and the move
        raise NoSuchMovement("Ese movimiento no existe.")
    if outcome == "transfer":
        raise CannotChoose(
            "Un lado de un traspaso no se mueve: deshaz el traspaso antes."
        )
    if outcome == "joined":
        raise CannotChoose("Una línea del extracto de su cuenta ya lo ha juntado.")
    return Change(change_id=outcome, summary=summary)


def turn_into_transfer(
    store: Store,
    movement_id: int,
    choice: TransferChoice,
    now: datetime,
    ai: AI | None,
) -> Change:
    """The refunds of an expense go back to pending with a new proposal, as when it
    is deleted; undo puts everything back."""
    movement = read_movement(store, movement_id)
    account = next((a for a in store.accounts() if a["name"] == choice.account), None)
    if account is None:
        raise InvalidChoice(f"No hay ninguna cuenta «{choice.account}».")
    if account["name"] == movement.account:
        raise InvalidChoice("Un traspaso va a otra cuenta, no a la suya.")
    toward = "a" if movement.amount_cents < 0 else "desde"
    summary = f"Traspaso {toward} {choice.account}: {describe(movement)}."
    outcome = store.turn_into_transfer(
        movement_id,
        account_id=account["id"],
        summary=summary,
        changed_at=now,
        redirect=on_removal(ai),
    )
    if outcome == "no_movement":  # deleted between the read and the transfer
        raise NoSuchMovement("Ese movimiento no existe.")
    if outcome == "is_transfer":
        raise CannotChoose("Ese movimiento ya es un traspaso.")
    return Change(change_id=outcome, summary=summary)


def expect_refund(
    store: Store, movement_id: int, expected: ExpectedRefund, now: datetime
) -> Change:
    """Marking does not confirm: the expense waits in the inbox as it did."""
    expense = read_movement(store, movement_id)
    if not any(split.kind == "expense" for split in expense.splits):
        raise CannotChoose("Solo un gasto puede estar por cobrar.")
    cost = -expense.amount_cents
    cents = expected.amount_cents
    if expected.fraction is not None:
        numerator, denominator = map(int, expected.fraction.split("/"))
        # In integers, half a cent up: 1/2 of 12,35 € is 6,18 €.
        cents = (2 * cost * numerator + denominator) // (2 * denominator)
    if cents is None and expense.expected_refund_cents is None:
        # Logged, it would change nothing and still block undoing what came before it.
        raise CannotChoose("Ese gasto no está por cobrar.")
    if cents is None:
        summary = f"Ya no está por cobrar {describe(expense)}."
    elif cents > cost:
        raise InvalidChoice(f"No puedes esperar más de lo que costó: {euros(cost)}.")
    else:
        summary = f"Por cobrar {euros(cents)} de {describe(expense)}."
    change_id = store.expect_refund(
        movement_id, expected_cents=cents, summary=summary, changed_at=now
    )
    if change_id is None:  # deleted between the read and the mark
        raise NoSuchMovement("Ese movimiento no existe.")
    return Change(change_id=change_id, summary=summary)
