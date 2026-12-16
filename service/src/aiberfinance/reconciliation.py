"""Reconciliation: per bank account, whether a month's statements and movements agree.
A month is squared when all four checks pass; it is computed on every read, so it is lost
the moment something in the month changes."""

from datetime import date, timedelta

from pydantic import BaseModel

from aiberfinance.store import Store


class MissingStretch(BaseModel):
    after: str  # the day of the last line before the gap
    before: str  # the day of the first line after it


class LineWithoutMovement(BaseModel):
    date: str
    text: str
    amount_cents: int


class MovementWithoutLine(BaseModel):
    id: int
    date: str
    text: str
    amount_cents: int


class AccountReconciliation(BaseModel):
    account: str
    squared: bool
    no_line_missing: bool  # the balances of the lines chain
    every_line_has_movement: bool  # settlements and top-ups aside
    no_movement_without_line: bool  # from the account's start date up to the month
    uploads_reach_the_5th: bool  # of the next month
    missing_stretches: list[MissingStretch]  # those that touch the month
    lines_without_movement: list[LineWithoutMovement]
    movements_without_line: list[MovementWithoutLine]


class Reconciliation(BaseModel):
    month: str  # 'YYYY-MM'
    accounts: list[AccountReconciliation]  # bank accounts; credit cards come later


def read_reconciliation(store: Store, month: str) -> Reconciliation:
    first = date.fromisoformat(f"{month}-01")
    next_month = (first + timedelta(days=31)).replace(day=1)
    return Reconciliation(
        month=month,
        accounts=[
            _reconcile(store, account, first, next_month)
            for account in store.bank_accounts()
        ],
    )


def _reconcile(
    store: Store, account: dict[str, object], first: date, next_month: date
) -> AccountReconciliation:
    account_id = int(str(account["id"]))
    uploaded_until = account["uploaded_until"]
    stretches = [
        MissingStretch(**s)
        for s in store.missing_stretches(account_id)
        # The gap lies between two days; it touches the month when they straddle it.
        if s["after"] < next_month.isoformat() and s["before"] >= first.isoformat()
    ]
    lines = store.lines_without_movement(account_id, first.isoformat()[:7])
    movements = store.movements_without_line(
        account_id, str(account["start_date"]), next_month.isoformat()
    )
    checks = {
        "no_line_missing": not stretches,
        "every_line_has_movement": not lines,
        "no_movement_without_line": not movements,
        "uploads_reach_the_5th": uploaded_until is not None
        and str(uploaded_until) >= next_month.replace(day=5).isoformat(),
    }
    return AccountReconciliation(
        account=str(account["name"]),
        squared=all(checks.values()),
        missing_stretches=stretches,
        lines_without_movement=[LineWithoutMovement(**line) for line in lines],
        movements_without_line=[MovementWithoutLine(**m) for m in movements],
        **checks,
    )
