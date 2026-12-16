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
    id: int  # to mark it by hand as a settlement or a top-up
    date: str
    text: str
    amount_cents: int


class LineToJoin(BaseModel):
    id: int
    date: str  # the bank's operation date
    text: str
    amount_cents: int
    movement_id: int | None  # the movement the line brought, which joining deletes


class MovementWithoutLine(BaseModel):
    id: int
    date: str
    text: str
    amount_cents: int
    # A statement of its account covers five days past its date: the owner decides
    # whether it existed, which line it is or which account it belongs to.
    flagged: bool
    lines_to_join: list[LineToJoin]  # its account's, its direction, near its date


class CorrectedAmount(BaseModel):
    """A movement whose statement line joined it with another amount, which it took."""

    id: int
    date: str
    text: str
    amount_cents: int  # the statement's
    notice_amount_cents: int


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
    # Dated in the month, each to separate if its join was wrong.
    corrected_amounts: list[CorrectedAmount]


class Reconciliation(BaseModel):
    month: str  # 'YYYY-MM'
    accounts: list[AccountReconciliation]  # bank accounts; credit cards come later


def read_reconciliation(store: Store, month: str) -> Reconciliation:
    # Days as 'YYYY-MM-DD' text, not dates: the API accepts any four-digit year.
    year, number = int(month[:4]), int(month[5:])
    first = f"{month}-01"
    next_month = f"{year + (number == 12):04d}-{number % 12 + 1:02d}"
    return Reconciliation(
        month=month,
        accounts=[
            _reconcile(store, account, first, next_month)
            for account in store.bank_accounts()
        ],
    )


def _reconcile(
    store: Store, account: dict[str, object], first: str, next_month: str
) -> AccountReconciliation:
    account_id = int(str(account["id"]))
    uploaded_until = account["uploaded_until"]
    stretches = [
        MissingStretch(**s)
        for s in store.missing_stretches(account_id)
        # The gap lies between two days; it touches the month when they straddle it.
        if s["after"] < f"{next_month}-01" and s["before"] >= first
    ]
    lines = store.lines_without_movement(account_id, first[:7])
    movements = store.movements_without_line(
        account_id, str(account["start_date"]), f"{next_month}-01"
    )
    checks = {
        "no_line_missing": not stretches,
        "every_line_has_movement": not lines,
        "no_movement_without_line": not movements,
        "uploads_reach_the_5th": uploaded_until is not None
        and str(uploaded_until) >= f"{next_month}-05",
    }
    return AccountReconciliation(
        account=str(account["name"]),
        squared=all(checks.values()),
        missing_stretches=stretches,
        lines_without_movement=[LineWithoutMovement(**line) for line in lines],
        movements_without_line=[
            MovementWithoutLine(
                **m,
                flagged=uploaded_until is not None
                and (date.fromisoformat(m["date"]) + timedelta(days=5)).isoformat()
                <= str(uploaded_until),
                lines_to_join=[
                    LineToJoin(**line) for line in store.lines_to_join(m["id"])
                ],
            )
            for m in movements
        ],
        corrected_amounts=[
            CorrectedAmount(**m) for m in store.corrected_amounts(account_id, first[:7])
        ],
        **checks,
    )
