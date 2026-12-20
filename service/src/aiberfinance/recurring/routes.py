"""The API's recurring payments, and the answer to «¿Se repite cada mes?»."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import FastAPI, Query

from aiberfinance.ai.port import AI
from aiberfinance.changes.schemas import Change
from aiberfinance.recurring.recurring import (
    add_recurring,
    change_recurring,
    mark_recurring,
    read_recurring,
    stop_recurring,
)
from aiberfinance.recurring.repeat_suggestions import dismiss_repeat_suggestion
from aiberfinance.recurring.schemas import (
    Marked,
    NewRecurring,
    Recurring,
    RecurringPatch,
    RepeatDismissal,
    Stop,
)
from aiberfinance.rules.schemas import RuleChange
from aiberfinance.shared.bounds import DATED_MONTH, Id
from aiberfinance.store import Store


def add_recurring_routes(
    app: FastAPI, store: Store, now: Callable[[], datetime], *, ai: AI | None
) -> None:
    @app.post("/api/repeat-suggestions/dismiss")
    def dismiss_suggestion(dismissal: RepeatDismissal) -> Change:
        """«No»: the merchant does not repeat; its card never comes back."""
        return dismiss_repeat_suggestion(store, dismissal, now())

    @app.post("/api/movements/{movement_id}/recurring")
    def mark_as_recurring(movement_id: Id, marked: Marked) -> RuleChange:
        """Make the expense a recurring payment: its rule gains the frequency."""
        return mark_recurring(store, movement_id, marked, now(), ai)

    @app.get("/api/recurring")
    def get_recurring(
        month: Annotated[str | None, Query(pattern=DATED_MONTH)] = None,
    ) -> Recurring:
        """month defaults to this month on the service's clock."""
        return read_recurring(store, month or now().strftime("%Y-%m"))

    @app.post("/api/recurring")
    def add_recurring_payment(new: NewRecurring) -> RuleChange:
        return add_recurring(store, new, now(), ai)

    @app.patch("/api/recurring/{rule_id}")
    def edit_recurring_payment(rule_id: Id, patch: RecurringPatch) -> RuleChange:
        return change_recurring(store, rule_id, patch, now(), ai)

    @app.post("/api/recurring/{rule_id}/stop")
    def stop_recurring_payment(rule_id: Id, stop: Stop) -> Change:
        """«Ya no lo pago»: not expected from stop.month on."""
        return stop_recurring(store, rule_id, stop, now())
