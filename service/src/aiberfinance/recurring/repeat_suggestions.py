"""«¿Se repite cada mes?»: the same merchant and amount in two consecutive months, with
no recurring payment for the merchant, asks in the Inbox. «Sí» is «Se repite» on the
expense (mark_recurring); «No» is remembered and the card never comes back."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from aiberfinance.changes.changes import Change
from aiberfinance.rules.proposals import merchant_key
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


def _first_day(month: int) -> str:
    return f"{(month - 1) // 12:04}-{(month - 1) % 12 + 1:02}-01"


def repeat_suggestions(store: Store, this_month: str) -> list[RepeatSuggestion]:
    """The pairs of consecutive months of which the second is this month or the one
    before: an older pair is a payment that ended, and this bounds what is read."""
    recent = _months(this_month) - 1
    payments = {p["id"]: p for p in store.recurring_payments()}
    dismissed = store.repeat_dismissed()
    groups: dict[tuple[tuple[str, ...], int], list[dict[str, Any]]] = {}
    for charge in store.expense_history(_first_day(recent - 1)):
        pair = (merchant_key(charge["merchant"]), charge["amount_cents"])
        groups.setdefault(pair, []).append(charge)
    found = []
    for (merchant, amount), group in groups.items():
        latest = group[-1]
        months = {_months(charge["date"]) for charge in group}
        # A payment covers a pair of months unless it was stopped at or before the
        # first: after «Ya no lo pago» it takes two new charges to ask again.
        rule = store.expense_rule(latest["merchant"], amount)
        stopped = payments.get(rule[0]) if rule else None
        if _subject(merchant) not in dismissed and any(
            month + 1 in months
            and month + 1 >= recent
            and not (
                stopped
                and (
                    stopped["until_month"] is None
                    or month < _months(stopped["until_month"])
                )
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
    store: Store, this_month: str, before: list[RepeatSuggestion]
) -> list[RepeatSuggestion]:
    """The suggestions now that were not asked before."""
    asked = {(merchant_key(s.merchant), s.amount_cents) for s in before}
    return [
        s
        for s in repeat_suggestions(store, this_month)
        if (merchant_key(s.merchant), s.amount_cents) not in asked
    ]


def dismiss_repeat_suggestion(
    store: Store, dismissal: RepeatDismissal, now: datetime
) -> Change:
    """«No»: the card never comes back for the merchant."""
    asked = next(
        (
            s
            for s in repeat_suggestions(store, now.strftime("%Y-%m"))
            if merchant_key(s.merchant) == merchant_key(dismissal.merchant)
        ),
        None,
    )
    if asked is None:
        raise NoRepeatSuggestion("Ese pago no tiene ninguna pregunta de si se repite.")
    summary = f"Anotado que {asked.merchant} no se repite, con ningún importe."
    change_id = store.dismiss_repeat(
        _subject(merchant_key(asked.merchant)), summary=summary, changed_at=now
    )
    if change_id is None:  # answered between the read and the write
        raise NoRepeatSuggestion("Ese pago no tiene ninguna pregunta de si se repite.")
    return Change(change_id=change_id, summary=summary)
