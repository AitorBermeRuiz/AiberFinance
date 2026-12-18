"""«¿Se repite cada mes?»: the same merchant and amount in two consecutive months, with
no recurring payment for the merchant, asks in the Inbox. «Sí» is «Se repite» on the
expense (mark_recurring); «No» is remembered and the card never comes back."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from aiberfinance.changes import Change
from aiberfinance.movements import euros
from aiberfinance.proposals import merchant_key
from aiberfinance.store import Store


class RepeatSuggestion(BaseModel):
    """«¿Se repite cada mes?» for a merchant and amount."""

    merchant: str  # as the latest charge wrote it
    amount_cents: int  # positive
    movement_id: int  # the latest charge: «Sí» marks it as repeating


class RepeatDismissal(BaseModel):
    """«No»: the merchant of the card the owner answers."""

    model_config = ConfigDict(extra="forbid")

    merchant: str


class NoRepeatSuggestion(Exception):
    pass


def _months(day: str) -> int:
    """'2026-09-05' or '2026-09' as a count of months, so that consecutive ones differ by 1."""
    return int(day[:4]) * 12 + int(day[5:7])


def _subject(key: tuple[str, ...]) -> str:
    return " ".join(key)


def repeat_suggestions(store: Store) -> list[RepeatSuggestion]:
    payments = store.recurring_payments()
    dismissed = store.repeat_dismissed()
    groups: dict[tuple[tuple[str, ...], int], list[dict[str, Any]]] = {}
    for charge in store.expense_history():
        pair = (merchant_key(charge["merchant"]), charge["amount_cents"])
        groups.setdefault(pair, []).append(charge)
    found = []
    for (merchant, amount), group in groups.items():
        latest = group[-1]
        months = {_months(charge["date"]) for charge in group}
        # A payment covers a pair of months unless it was stopped at or before the
        # first: after «Ya no lo pago» it takes two new charges to ask again.
        covered = [
            p
            for p in payments
            if p["match_text"].casefold() in latest["merchant"].casefold()
        ]
        if _subject(merchant) not in dismissed and any(
            month + 1 in months
            and not any(
                p["until_month"] is None or month < _months(p["until_month"])
                for p in covered
            )
            for month in months
        ):
            found.append(
                RepeatSuggestion(
                    merchant=latest["merchant"],
                    amount_cents=amount,
                    movement_id=latest["id"],
                )
            )
    return found


def brought_since(
    store: Store, before: list[RepeatSuggestion]
) -> list[RepeatSuggestion]:
    """The suggestions now that were not asked before."""
    asked = {(merchant_key(s.merchant), s.amount_cents) for s in before}
    return [
        s
        for s in repeat_suggestions(store)
        if (merchant_key(s.merchant), s.amount_cents) not in asked
    ]


def dismiss_repeat_suggestion(
    store: Store, dismissal: RepeatDismissal, now: datetime
) -> Change:
    """«No»: the card never comes back for the merchant."""
    asked = next(
        (
            s
            for s in repeat_suggestions(store)
            if merchant_key(s.merchant) == merchant_key(dismissal.merchant)
        ),
        None,
    )
    if asked is None:
        raise NoRepeatSuggestion("Ese pago no tiene ninguna pregunta de si se repite.")
    summary = (
        f"Anotado que {asked.merchant} no se repite ({euros(asked.amount_cents)})."
    )
    change_id = store.dismiss_repeat(
        _subject(merchant_key(asked.merchant)), summary=summary, changed_at=now
    )
    if change_id is None:  # answered between the read and the write
        raise NoRepeatSuggestion("Ese pago no tiene ninguna pregunta de si se repite.")
    return Change(change_id=change_id, summary=summary)
