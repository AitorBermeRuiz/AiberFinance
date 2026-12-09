"""Proposals: what the code proposes for a new movement, and why in one sentence."""

from collections.abc import Callable
from typing import Literal, NamedTuple

from aiberfinance.store import Store


class Proposal(NamedTuple):
    category: str
    basis: str  # where it comes from: 'memory', or 'fallback' when no step applies


OTROS = Proposal("Otros", "fallback")
OTROS_INGRESOS = Proposal("Otros ingresos", "fallback")


def propose_expense(
    store: Store, *, merchant: str | None, memo: str | None
) -> Proposal:
    """The first step that applies, in order; Otros when none does."""
    return next(
        (p for step in _EXPENSE_STEPS if (p := step(store, merchant, memo))), OTROS
    )


def reason(basis: str, category: str, merchant: str | None, memo: str | None) -> str:
    """The proposal's basis and category in one Spanish sentence for the owner."""
    if basis == "memory":
        where = f"en {merchant}" if merchant else f"con el concepto «{memo}»"
        return f"La última vez {where} fue {category}."
    if basis == "fallback" and category == OTROS_INGRESOS.category:
        return f"Los ingresos aún no se proponen: van a {category}."
    if basis == "fallback":
        return f"No se parece a nada confirmado: va a {category}."
    raise ValueError(f"no reason for the basis {basis!r}")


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


def _merchant_key(merchant: str) -> tuple[str, ...]:
    """Two charges are at the same merchant when they share the first word and, if it is
    made of letters only, the next one that is not an article or a preposition, in any
    case and without the country code a card notice ends with or the '*' that follows a
    payment service. What varies between charges comes later: the city, or a reference,
    a phone number or a web address, which also end the name when they come second."""
    first, *rest = merchant.upper().split()
    if rest and len(rest[-1]) == 2 and rest[-1].isalpha():
        rest.pop()  # the country code
    named = [word.lstrip("*") for word in rest if word not in _LINKING_WORDS]
    return (first, named[0]) if named and named[0].isalpha() else (first,)


# "PANADERIA LA ESPIGA" and "PANADERIA LA ROSA" are two bakeries.
_LINKING_WORDS = {"DE", "DEL", "EL", "LA", "LAS", "LOS"}


def _memo_key(memo: str) -> tuple[str, ...]:
    return tuple(memo.casefold().split())


_EXPENSE_STEPS: tuple[
    Callable[[Store, str | None, str | None], Proposal | None], ...
] = (_memory,)
