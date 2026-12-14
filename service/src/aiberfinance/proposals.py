"""Proposals: what the code proposes for a new movement, and why in one sentence."""

import re
import unicodedata
from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import partial
from typing import Any, Literal, NamedTuple

from aiberfinance.ai import (
    AI,
    AIUnavailable,
    CandidateExpense,
    ExpenseQuestion,
    RefundQuestion,
    ask_expense_category,
    ask_refund,
)
from aiberfinance.splitting import split_payment
from aiberfinance.store import Store
from aiberfinance.store.movements import AI_BASES


class Proposal(NamedTuple):
    category: str | None  # None for a refund: it counts in its expense's
    # Where it comes from: 'rule', 'memory', 'ai', 'ai_split' (the AI split a payment),
    # 'memo_amounts' (the AI read the amounts in its memo), 'expected_exact',
    # 'memo_merchant', 'contact_memory', 'expected', 'search', 'series',
    # 'ai_unavailable' when the AI failed and nothing else applies, or 'fallback' when
    # no step applies.
    basis: str
    refund_of: int | None = None  # the expense a refund pays back
    # A payment split among expenses: (expense id, cents), (None, cents) in category.
    parts: list[tuple[int | None, int]] | None = None
    rule_id: int | None = None  # the rule that classified it: it is born confirmed
    ai: str | None = None  # the AI's category, logged beside the code's proposal
    # The AI's parts of a payment, as parts are, logged beside the code's proposal
    # when they differ from it.
    ai_parts: list[tuple[int | None, int]] | None = None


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


def propose_incoming_payment(
    store: Store,
    *,
    day: date,
    amount_cents: int,
    time: str | None = None,
    memo: str | None = None,
    contact: str | None = None,
    ai: AI | None = None,
) -> Proposal:
    """The first step that applies, in order; Otros ingresos when none does. time,
    when known, leaves out the expenses after the payment. The AI is asked every time:
    when the code proposes, the AI's answer is logged beside it if it differs."""
    question = RefundQuestion(
        contact=contact,
        memo=memo,
        amount_cents=amount_cents,
        date=day,
        time=time,
        expenses=tuple(
            CandidateExpense(
                id=e["id"],
                merchant=e["merchant"],
                memo=e["memo"],
                category=e["category"],
                date=date.fromisoformat(e["date"]),
                time=e["time"],
                remaining_cents=e["remaining_cents"],
            )
            for e in _expenses_before(store, day, time)
            if e["remaining_cents"] > 0
        ),
    )
    try:
        answer = ask_refund(ai, question)
    except AIUnavailable:
        answer = None
    by_ai = None if answer is None else _ais_proposal(answer, amount_cents)
    # Steps 1 and 2 of the spec's order come with their tickets, each in its place.
    steps: list[Callable[[Store, date, int], Proposal | None]] = [
        _expected_refund_owed_exactly
    ]
    if _memo_amounts_sum(memo, amount_cents):  # a split written by who pays
        steps += [
            lambda *_: by_ai and by_ai._replace(basis="memo_amounts"),
            partial(_consecutive_expenses, time=time),
            _latest_expense_it_fits,
        ]
    else:
        steps += [
            partial(_memo_names_a_merchant, memo=memo),
            partial(_contact_memory, contact=contact),
            _expected_refund_it_fits,
            partial(_consecutive_expenses, time=time),
            lambda *_: by_ai,
            _latest_expense_it_fits,
        ]
    proposal = next(
        (p for step in steps if (p := step(store, day, amount_cents))),
        OTROS_INGRESOS,
    )
    if (
        by_ai is None
        or proposal.basis in AI_BASES
        or _as_parts(proposal, amount_cents) == _as_parts(by_ai, amount_cents)
        # "not a refund" names no income category: any income the code proposed agrees
        or (answer == [] and all(e is None for e, _, _ in _as_parts(proposal, 0)))
    ):
        return proposal
    return proposal._replace(ai_parts=by_ai.parts or [(by_ai.refund_of, amount_cents)])


def _ais_proposal(answer: list[tuple[int, int]], amount_cents: int) -> Proposal:
    """The AI's parts as a proposal: what they leave of the payment is income."""
    if not answer:  # not a refund
        return Proposal(OTROS_INGRESOS.category, "ai")
    (expense, cents), *more = answer
    if not more and cents == amount_cents:
        return Proposal(None, "ai", refund_of=expense)
    rest = amount_cents - sum(cents for _, cents in answer)
    parts: list[tuple[int | None, int]] = [*answer, *([(None, rest)] if rest else [])]
    return Proposal(OTROS_INGRESOS.category, "ai_split", parts=parts)


def _as_parts(
    proposal: Proposal, amount_cents: int
) -> set[tuple[int | None, str | None, int]]:
    """(expense id, category, cents) of each split the proposal makes."""
    parts = proposal.parts or [(proposal.refund_of, amount_cents)]
    return {(e, None if e else proposal.category, cents) for e, cents in parts}


def _memo_amounts_sum(memo: str | None, amount_cents: int) -> bool:
    """The memo writes two amounts or more that sum the payment ("29,58 cena 11,79
    copas")."""
    amounts = re.findall(r"\d+(?:[.,]\d{1,2})?", memo or "")
    total = sum(Decimal(a.replace(",", ".")) for a in amounts)
    return len(amounts) > 1 and total * 100 == amount_cents


def reason(
    basis: str,
    category: str | None,
    merchant: str | None,
    memo: str | None,
    refund_of: dict[str, Any] | None = None,
) -> str:
    """The proposal in one Spanish sentence for the owner. refund_of: the proposed
    expense's who and date, None when it was deleted or it is not a refund."""
    if basis == "memo_amounts":
        return "El concepto trae importes y la IA lo ha propuesto según ellos."
    if basis == "ai_split":
        return "La IA lo reparte entre varios gastos."
    if basis in _WHY_THAT_EXPENSE and category is None:  # a refund
        if refund_of is None:
            return "Se propuso como reembolso de un gasto que ya no existe."
        who = refund_of["who"] or "un gasto sin comercio"
        day = date.fromisoformat(refund_of["date"]).strftime("%d/%m")
        return f"Reembolso de {who} del {day}: {_WHY_THAT_EXPENSE[basis]}."
    if basis == "series":
        return (
            "Llegó tras varios gastos seguidos de la misma categoría y no cabe en el "
            "último: repartido entre ellos, primero lo que estuviera por cobrar y el "
            "resto en proporción a lo que le queda a cada uno."
        )
    if basis == "contact_memory":
        return f"La última vez que te pagó este importe fue {category}."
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
    "memo_merchant": "el concepto nombra su comercio",
    "contact_memory": "la última vez que te pagó este importe fue un reembolso en "
    "ese comercio",
    "expected": "estaba por cobrar y este pago cabía en lo que le faltaba",
    "search": "el gasto más reciente de los últimos 30 días donde cabe",
    "ai": "lo propone la IA",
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


def _memo_names_a_merchant(
    store: Store, day: date, amount_cents: int, memo: str | None
) -> Proposal | None:
    """Step 4: the latest expense the payment fits in whose merchant name, or the
    display name of a rule for its merchant, has a word that starts with a word of the
    memo ("cine" names "CINES EJEMPLO")."""
    wanted = {w for w in _words(memo or "") if w.upper() not in _LINKING_WORDS}
    if not wanted:
        return None
    rules = store.rules()

    def named(merchant: str) -> bool:
        names = [merchant_name(merchant)] + [
            r["display_name"]
            for r in rules
            if r["display_name"] and r["match_text"].casefold() in merchant.casefold()
        ]
        return any(
            word.startswith(w)
            for name in names
            for word in _words(name)
            for w in wanted
        )

    return _refund_of_the_latest(
        "memo_merchant",
        (
            expense
            for expense in store.refund_candidates(day, amount_cents)
            if expense["merchant"] and named(expense["merchant"])
        ),
    )


def _words(text: str) -> list[str]:
    """The words of three characters or more that are not a number, in lower case and
    without accents: bank texts come in capitals without them."""
    plain = unicodedata.normalize("NFD", text.casefold())
    plain = plain.encode("ascii", "ignore").decode()
    return [
        w for w in re.findall(r"[a-z0-9]+", plain) if len(w) >= 3 and not w.isdigit()
    ]


def _contact_memory(
    store: Store, day: date, amount_cents: int, contact: str | None
) -> Proposal | None:
    """Step 5: where the owner confirmed the last payment of this amount from the
    contact: the same income category, or the refund of the latest expense the payment
    fits in at the same merchant."""
    splits = store.confirmed_payment_splits(contact, amount_cents) if contact else []
    if len(splits) != 1:  # never paid it, or split: no one place to remember
        return None
    category, merchant = splits[0]
    if category is not None:
        return Proposal(category, "contact_memory")
    if merchant is None:  # its expense has no merchant, or is gone
        return None
    key = _merchant_key(merchant)
    return _refund_of_the_latest(
        "contact_memory",
        (
            expense
            for expense in store.refund_candidates(day, amount_cents)
            if expense["merchant"] and _merchant_key(expense["merchant"]) == key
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


def _consecutive_expenses(
    store: Store, day: date, amount_cents: int, time: str | None
) -> Proposal | None:
    """Step 7: from the last expense of 5 € or more before the payment, back through those of its category
    with 3 hours or less between one and the next; a cheaper one neither joins nor
    cuts. When the payment does not fit in the last but fits in what they all have
    left, split among them as the owner's split would."""
    before = _expenses_before(store, day, time)
    expenses = [e for e in before if e["cost_cents"] >= 500]
    # A cheaper last expense the payment fits in also lets the order go on.
    if not expenses or any(
        e["remaining_cents"] >= amount_cents for e in (before[0], expenses[0])
    ):
        # Nothing before it, or it fits in the last: the order goes on, so the AI and
        # the latest expense it fits decide, as the prototype did. This step splits.
        return None
    consecutive = expenses[:1]
    for earlier in expenses[1:]:
        later = consecutive[-1]
        joined = (
            earlier["category"] == later["category"]
            # with no time, nothing says how far apart they are
            and earlier["time"] is not None
            and later["time"] is not None
            and _moment(later) - _moment(earlier) <= timedelta(hours=3)
        )
        if not joined:
            break
        consecutive.append(earlier)
    consecutive = [e for e in consecutive if e["remaining_cents"] > 0]
    if (
        len(consecutive) < 2
        or sum(e["remaining_cents"] for e in consecutive) < amount_cents
    ):
        return None
    return Proposal(
        OTROS_INGRESOS.category,
        "series",
        parts=split_payment(amount_cents, consecutive, {}),
    )


def _expenses_before(store: Store, day: date, time: str | None) -> list[dict[str, Any]]:
    """The expenses of the 30 days up to the payment, the latest first."""
    return [
        e
        for e in store.recent_expenses(day)
        # the same day, a later time: it came after the payment
        if not (e["date"] == day.isoformat() and time and (e["time"] or "") > time)
    ]


def _moment(expense: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(f"{expense['date']}T{expense['time']}")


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
