"""The surplus of the months an upload settles, beside what their reminder said."""

from collections.abc import Iterable, Sequence
from datetime import date, timedelta
from typing import Any

from aiberfinance.budget.budget import read_budget
from aiberfinance.statements.schemas import FirmSurplus
from aiberfinance.store import Store


class FirmSurpluses:
    """Made before the upload is stored, and asked once it is."""

    def __init__(
        self,
        store: Store,
        covered: str | None,  # up to what day its account or card was, before it
        covers_until: str,
        lines: Sequence[dict[str, Any]],
        months: Iterable[str],  # those of its lines
        missing: Iterable[tuple[str, str]],  # the account's stretches, before it
    ) -> None:
        # A month squares once the uploads reach the 5th of the next one, so a file settles
        # none before the month of five days before its account or card was covered up to, nor
        # before that of its first line or of a gap its lines may fill. The first file of an
        # account may settle any.
        since = ""
        if covered:
            reached = date.fromisoformat(min(covered, covers_until)) - timedelta(days=5)
            filled = [
                after[:7]
                for after, before in missing
                if any(after <= line["day"] <= before for line in lines)
            ]
            since = min([reached.isoformat()[:7], *months, *filled])
        self._store = store
        self._reminded = {
            month: cents
            for month, cents in store.surplus_reminders().items()
            if month >= since
        }
        self._before = {month: _firm(store, month) for month in self._reminded}

    def settled(self) -> list[FirmSurplus]:
        return [
            FirmSurplus(month=month, surplus_cents=firm, reminded_cents=cents)
            for month, cents in self._reminded.items()
            if (firm := _firm(self._store, month)) is not None
            and firm not in (self._before[month], cents)
        ]


def _firm(store: Store, month: str) -> int | None:
    """What is left over in a squared month, 0 when nothing is; None while it is not
    squared, as something may still change it."""
    personal = read_budget(store, month).personal
    return (personal.surplus_cents or 0) if personal.squared else None
