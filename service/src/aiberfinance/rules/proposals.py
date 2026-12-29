"""Proposals: what the code proposes for a new movement, and why in one sentence."""

from collections.abc import Callable
from datetime import date
from typing import Any, Literal, NamedTuple

from aiberfinance.ai.port import (
    AI,
    AIUnavailable,
    ExpenseQuestion,
    ask_expense_category,
)
from aiberfinance.store import Store


class Proposal(NamedTuple):
    category: str | None  # None for a refund: it counts in its expense's
    # Where it comes from: 'rule', 'memory', 'ai', 'ai_split' (the AI split a payment),
    # 'memo_amounts' (the AI read the amounts in its memo), 'rule_expected' (a rule
    # after its asset's expected refunds), 'rule_waiting' (a refund rule whose
    # expense has not arrived), 'expected_exact',
    # 'memo_merchant', 'contact_memory', 'expected', 'search', 'series',
    # 'same_merchant' (a refund from a shop), 'unknown_expense' (nothing says which
    # expense a payment pays back), 'received_transfer' (a received transfer with no
    # sender), 'own_transfer' (a line that names the owner), 'own_transfer_side' (the
    # other bank's line of one),
    # 'ai_unavailable' when the AI failed and nothing else applies, or 'fallback' when
    # no step applies.
    basis: str
    refund_of: int | None = None  # the expense a refund pays back
    # A payment split among expenses: (expense id, cents), (None, cents) in category.
    parts: list[tuple[int | None, int]] | None = None
    rule_id: int | None = None  # the rule that classified it
    asset_id: int | None = None  # rent: the asset of its income
    ai: str | None = None  # the AI's category, logged beside the code's proposal
    # The AI's parts of a payment, as parts are, logged beside the code's proposal
    # when they differ from it.
    ai_parts: list[tuple[int | None, int]] | None = None
    ai_failed: bool = False  # a payment's: the AI was asked and did not answer
    other_account_id: int | None = None  # a transfer: the account of its other side
    # A transfer whose other side already exists as a movement of that account, which it
    # pairs with instead of creating one.
    pair_with: int | None = None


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
    # The owner may have retired the category while the AI thought: it answered from the
    # categories it was sent, and a retired one cannot be written.
    live = {c["name"] for c in store.categories() if c["kind"] == "expense"}
    if answer not in live:
        answer = None
    if remembered := _memory(store, merchant, memo):
        return remembered._replace(ai=answer)
    return Proposal(answer, "ai") if answer else fallback


def reason(
    basis: str,
    category: str | None,
    merchant: str | None,
    memo: str | None,
    refund_of: dict[str, Any] | None = None,
    refund_merchant: str | None = None,
    other_account: str | None = None,
    ai_failed: bool = False,
) -> str:
    """The proposal in one Spanish sentence for the owner. refund_of: the proposed
    expense's who and date, None when it was deleted or it is not a refund.
    refund_merchant: a waiting refund rule's, None when the rule is gone.
    other_account: a proposed transfer's. ai_failed: a payment's, decided without the
    AI's answer."""
    if ai_failed:
        why = reason(
            basis, category, merchant, memo, refund_of, refund_merchant, other_account
        )
        return f"La IA no ha respondido. {why}"
    if basis == "received_transfer":
        return (
            "Una transferencia recibida sin remitente se propone como traspaso desde "
            f"{other_account}."
        )
    if basis == "built_in" and other_account:
        return f"Es un movimiento del cajero: se confirma como traspaso con {other_account}."
    if basis == "built_in" and category:
        return f"El concepto de tu Bizum nombra la categoría {category}."
    if basis == "own_transfer":
        return (
            f"El extracto lo nombra a ti: se propone como traspaso con {other_account}."
        )
    if basis == "own_transfer_side":
        return (
            "Es el otro lado de una transferencia tuya que el extracto de "
            f"{other_account} nombra."
        )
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
    if basis == "rule_waiting" and refund_merchant is None:  # the rule is gone
        return f"Lo esperaba una regla tuya que ya no existe: va a {category}."
    if basis == "rule_waiting":
        return (
            f"Una regla tuya lo paga al próximo gasto en {refund_merchant}, que aún "
            "no ha llegado."
        )
    if basis == "rule_expected":
        settled = "saldar lo que quedaba por cobrar de los gastos de su origen"
        if category is None:  # all of it settled them
            return f"Una regla tuya lo usa para {settled}."
        return f"Una regla tuya lo pone en {category} tras {settled}."
    if basis == "rule":  # rebuilt on every read: the rule may be gone by then
        return f"Una regla tuya lo pone en {category}."
    if basis == "ai":
        return f"La IA lo pone en {category}."
    if basis == "memory":
        where = f"en {merchant}" if merchant else f"con el concepto «{memo}»"
        return f"La última vez {where} fue {category}."
    if basis == "unknown_expense":
        return (
            "No sé qué gasto devuelve: mientras no lo elijas, cuenta en "
            f"{OTROS_INGRESOS.category}."
        )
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
    "same_merchant": "es el último gasto en ese comercio donde cabe",
    "search": "es una suposición, por ser el gasto más reciente donde cabe",
    "ai": "lo propone la IA",
    "rule": "una regla tuya lo devuelve a ese comercio",
    "built_in": "las dos líneas del mismo comercio y día se anulan",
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
        column, key, text = "merchant", merchant_key, merchant
    elif memo:
        column, key, text = "memo", _memo_key, memo
    else:
        return None
    wanted = key(text)
    # shortcut: a merchant never seen reads every confirmed expense, a few thousand rows a
    # year; look by the key in SQL if the capture budget is ever at risk.
    category = store.latest_expense_category(column, lambda seen: key(seen) == wanted)
    return Proposal(category, "memory") if category else None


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


def merchant_key(merchant: str) -> tuple[str, ...]:
    """Two charges are at the same merchant when their names share the words that are
    not an article or a preposition, in any case and without the '*'."""
    first, *rest = merchant_name(merchant).upper().split()
    return (first, *(w.lstrip("*") for w in rest if w not in _LINKING_WORDS))


# "PANADERIA LA ESPIGA" and "PANADERIA LA ROSA" are two bakeries.
_LINKING_WORDS = {"DE", "DEL", "EL", "LA", "LAS", "LOS"}


def _memo_key(memo: str) -> tuple[str, ...]:
    return tuple(memo.casefold().split())
