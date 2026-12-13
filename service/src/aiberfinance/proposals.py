"""Proposals: what the code proposes for a new movement, and why in one sentence."""

from collections.abc import Callable, Iterable
from datetime import date
from typing import Any, Literal, NamedTuple

from aiberfinance.ai import AI, AIUnavailable, ExpenseQuestion, ask_expense_category
from aiberfinance.store import Store


class Proposal(NamedTuple):
    category: str | None  # None for a refund: it counts in its expense's
    # Where it comes from: 'rule', 'memory', 'ai', 'expected_exact', 'expected',
    # 'search', 'ai_unavailable' when the AI failed and nothing else applies, or
    # 'fallback' when no step applies.
    basis: str
    refund_of: int | None = None  # the expense a refund pays back
    rule_id: int | None = None  # the rule that classified it: it is born confirmed
    ai: str | None = None  # the AI's category, logged beside the code's proposal


OTROS = Proposal("Otros", "fallback")
OTROS_INGRESOS = Proposal("Otros ingresos", "fallback")
AI_UNAVAILABLE = Proposal("Otros", "ai_unavailable")


def propose_expense(
    store: Store,
    *,
    merchant: str | None,
    memo: str | None,
    cost_cents: int,
    day: date,
    time: str | None = None,
    contact: str | None = None,
    ai: AI | None = None,
) -> Proposal:
    """A rule, else memory, else the AI's answer, else Otros, saying so when the AI
    failed. The AI is asked whenever no rule applies: beside memory, its answer is
    logged as the alternative. cost_cents is what the expense cost, positive."""
    if ruled := _rule(store, merchant, cost_cents):
        return ruled
    question = ExpenseQuestion(
        merchant=merchant,
        memo=memo,
        contact=contact,
        cost_cents=cost_cents,
        date=day,
        time=time,
        categories=tuple(
            (c["name"], c["description"])
            for c in store.categories()
            if c["kind"] == "expense"
        ),
    )
    fallback = OTROS
    try:
        answer = ask_expense_category(ai, question)
    except AIUnavailable:
        answer, fallback = None, AI_UNAVAILABLE
    if remembered := _memory(store, merchant, memo):
        return remembered._replace(ai=answer)
    return Proposal(answer, "ai") if answer else fallback


def propose_incoming_payment(store: Store, *, day: date, amount_cents: int) -> Proposal:
    """The first step that applies, in order; Otros ingresos when none does."""
    return next(
        (p for step in _INCOMING_STEPS if (p := step(store, day, amount_cents))),
        OTROS_INGRESOS,
    )


def reason(
    basis: str,
    category: str | None,
    merchant: str | None,
    memo: str | None,
    refund_of: dict[str, Any] | None = None,
) -> str:
    """The proposal in one Spanish sentence for the owner. refund_of: the proposed
    expense's who and date, None when it was deleted or it is not a refund."""
    if basis in _WHY_THAT_EXPENSE:
        if refund_of is None:
            return "Se propuso como reembolso de un gasto que ya no existe."
        who = refund_of["who"] or "un gasto sin comercio"
        day = date.fromisoformat(refund_of["date"]).strftime("%d/%m")
        return f"Reembolso de {who} del {day}: {_WHY_THAT_EXPENSE[basis]}."
    if basis == "rule":  # rebuilt on every read: the rule may be gone by then
        return f"Una regla tuya lo pone en {category}."
    if basis == "ai":
        return f"La IA lo pone en {category}."
    if basis == "memory":
        where = f"en {merchant}" if merchant else f"con el concepto «{memo}»"
        return f"La última vez {where} fue {category}."
    if basis == "fallback" and category == OTROS_INGRESOS.category:
        return (
            f"Ningún gasto de los últimos 30 días tiene sitio para él: va a {category}."
        )
    if basis == "fallback":
        return f"No se parece a nada confirmado: va a {category}."
    if basis == "ai_unavailable":
        return f"La IA no ha respondido: va a {category}."
    raise ValueError(f"no reason for the basis {basis!r}")


# Per basis of a proposed refund, what made the search choose its expense, in the past:
# the sentence is rebuilt on every read, and the mark may be gone by then.
_WHY_THAT_EXPENSE = {
    "expected_exact": "estaba por cobrar y le faltaba justo este importe",
    "expected": "estaba por cobrar y este pago cabía en lo que le faltaba",
    "search": "el gasto más reciente de los últimos 30 días donde cabe",
}


def _rule(store: Store, merchant: str | None, cost_cents: int) -> Proposal | None:
    """The owner's most specific expense rule for the merchant; never for a memo, as
    rules compare against bank text."""
    found = store.expense_rule(merchant, cost_cents) if merchant else None
    return Proposal(found[1], "rule", rule_id=found[0]) if found else None


def _memory(store: Store, merchant: str | None, memo: str | None) -> Proposal | None:
    """What the owner confirmed last time at the same merchant; with no merchant (a
    hand-entered expense), for the same memo."""
    column: Literal["merchant", "memo"]
    key: Callable[[str], tuple[str, ...]]
    if merchant:
        column, key, text = "merchant", _merchant_key, merchant
    elif memo:
        column, key, text = "memo", _memo_key, memo
    else:
        return None
    wanted = key(text)
    # shortcut: reads every confirmed expense on each capture, a few thousand rows a
    # year; look by the key in SQL if the capture budget is ever at risk.
    for remembered, category in store.confirmed_expense_texts(column):
        if key(remembered) == wanted:
            return Proposal(category, "memory")
    return None


def merchant_name(merchant: str) -> str:
    """The words of a bank's merchant text that name the merchant, as written: the first
    word and, if it is made of letters only after the '*' that follows a payment
    service, the next one that is not an article or a preposition, without the country
    code a card notice ends with. What varies between charges comes later: the city, or
    a reference, a phone number or a web address, which also end the name when they
    come second. The name is contained in every charge's text, so a rule can look for
    it: stored texts are trimmed, which leaves their words one space apart."""
    first, *rest = merchant.split()
    if rest and len(rest[-1]) == 2 and rest[-1].isalpha():
        rest.pop()  # the country code
    for index, word in enumerate(rest):
        if word.upper() not in _LINKING_WORDS:
            named = word.lstrip("*").isalpha()
            return " ".join([first, *rest[: index + 1]]) if named else first
    return first


def _merchant_key(merchant: str) -> tuple[str, ...]:
    """Two charges are at the same merchant when their names share the words that are
    not an article or a preposition, in any case and without the '*'."""
    first, *rest = merchant_name(merchant).upper().split()
    return (first, *(w.lstrip("*") for w in rest if w not in _LINKING_WORDS))


# "PANADERIA LA ESPIGA" and "PANADERIA LA ROSA" are two bakeries.
_LINKING_WORDS = {"DE", "DEL", "EL", "LA", "LAS", "LOS"}


def _memo_key(memo: str) -> tuple[str, ...]:
    return tuple(memo.casefold().split())


def _expected_refund_owed_exactly(
    store: Store, day: date, amount_cents: int
) -> Proposal | None:
    """Step 3: an expense marked expected refund that is still owed exactly the
    payment."""
    return _refund_of_the_latest(
        "expected_exact",
        (
            expense
            for expense in store.refund_candidates(day, amount_cents)
            if expense["owed_cents"] == amount_cents
        ),
    )


def _expected_refund_it_fits(
    store: Store, day: date, amount_cents: int
) -> Proposal | None:
    """Step 6: another expense marked expected refund, when the payment fits in what
    it is still owed. Never an asset's expense: only its tenant's rule settles those."""
    return _refund_of_the_latest(
        "expected",
        (
            expense
            for expense in store.refund_candidates(day, amount_cents)
            if (expense["owed_cents"] or 0) >= amount_cents and not expense["of_asset"]
        ),
    )


def _latest_expense_it_fits(
    store: Store, day: date, amount_cents: int
) -> Proposal | None:
    """Step 9: the most recent of the expenses the payment can pay back."""
    return _refund_of_the_latest("search", store.refund_candidates(day, amount_cents))


def _refund_of_the_latest(
    basis: str, expenses: Iterable[dict[str, Any]]
) -> Proposal | None:
    """The refund of the first of those expenses, which come the latest first."""
    expense = next(iter(expenses), None)
    return Proposal(None, basis, refund_of=expense["id"]) if expense else None


# Steps 1, 2, 4, 5, 7 and 8 of the spec's order come with their tickets, each in its
# place.
_INCOMING_STEPS: tuple[Callable[[Store, date, int], Proposal | None], ...] = (
    _expected_refund_owed_exactly,
    _expected_refund_it_fits,
    _latest_expense_it_fits,
)
