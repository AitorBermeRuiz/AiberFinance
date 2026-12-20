"""Reconciliation: per bank account, whether a month's statements and movements agree.
A month is squared when all four checks pass; it is computed on every read, so it is lost
the moment something in the month changes."""

from datetime import date, timedelta
from typing import Any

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


class CardReconciliation(BaseModel):
    """A credit card, squared by the same four checks but the balance chain: its lines
    sum its file's total instead."""

    card: str
    squared: bool
    lines_sum_the_file_total: bool
    every_line_has_movement: bool  # settlements and top-ups are lines of the account
    no_movement_without_line: bool
    uploads_reach_the_5th: bool
    unsettled_cents: int  # opening figure plus purchases minus settlements
    unsettled_matches_the_file: (
        bool | None
    )  # limit minus available; None without a file
    lines_without_movement: list[LineWithoutMovement]
    movements_without_line: list[MovementWithoutLine]


class BalanceEquation(BaseModel):
    """Why the system's balance is not the bank's: bank balance - unsettled + what is
    left on the virtual card = system balance (ADR 0004)."""

    account: str
    bank_balance_cents: int | None  # None while no line says it
    unsettled_cents: int
    loaded_cents: int  # onto the virtual card, by top-ups
    spent_cents: int  # with the virtual card
    left_cents: int  # its opening figure plus what was loaded minus what was spent
    system_balance_cents: int
    holds: bool


class Reconciliation(BaseModel):
    month: str  # 'YYYY-MM'
    accounts: list[AccountReconciliation]  # bank accounts
    cards: list[CardReconciliation]  # credit cards
    balance_equations: list[BalanceEquation]  # accounts that have such cards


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
        cards=[
            _reconcile_card(store, card, first, next_month)
            for card in store.cards()
            if card["kind"] == "credit"
        ],
        balance_equations=_equations(store),
    )


def is_squared(reconciliation: Reconciliation) -> bool:
    """Every bank account and credit card squared; no account or card at all is nothing
    squared, not a squared nothing."""
    return (
        bool(reconciliation.accounts or reconciliation.cards)
        and all(a.squared for a in reconciliation.accounts)
        and all(c.squared for c in reconciliation.cards)
    )


def statements_until(store: Store) -> str | None:
    """The earliest day the latest upload of any bank account or credit card covers up
    to: how far the statements reach as a whole (None when none was uploaded)."""
    credit_cards = [c for c in store.cards() if c["kind"] == "credit"]
    days = [
        str(x["uploaded_until"])
        for x in [*store.bank_accounts(), *credit_cards]
        if x["uploaded_until"] is not None
    ]
    return min(days, default=None)


def _unsettled(store: Store, card: dict[str, Any]) -> int:
    flows = store.card_flows(card["id"])
    return int(card["opening_cents"]) + flows["spent"] - flows["settled"]


def _reconcile_card(
    store: Store, card: dict[str, Any], first: str, next_month: str
) -> CardReconciliation:
    sums = store.card_statement_sums(card["id"], first[:7])
    lines = store.lines_without_movement(card["account_id"], first[:7], card["id"])
    movements = store.card_movements_without_line(
        card["id"], card["start_date"], f"{next_month}-01"
    )
    uploaded_until = card["uploaded_until"]
    checks = {
        "lines_sum_the_file_total": sums is not None and sums[0] == sums[1],
        "every_line_has_movement": not lines,
        "no_movement_without_line": not movements,
        "uploads_reach_the_5th": uploaded_until is not None
        and str(uploaded_until) >= f"{next_month}-05",
    }
    unsettled = _unsettled(store, card)
    bank = store.card_figures_of_the_bank(card["id"])
    return CardReconciliation(
        card=card["name"],
        squared=all(checks.values()),
        unsettled_cents=unsettled,
        unsettled_matches_the_file=None
        if bank is None
        else bank[0] - bank[1] == unsettled,
        lines_without_movement=[LineWithoutMovement(**line) for line in lines],
        # shortcut: a card's movement is never flagged nor joined by hand, as only an
        # account's lines are offered; flag it by the card's file if the owner needs to.
        movements_without_line=[
            MovementWithoutLine(**m, flagged=False, lines_to_join=[]) for m in movements
        ],
        **checks,
    )


def _equations(store: Store) -> list[BalanceEquation]:
    """Of the accounts that have cards: what the Reconciliation screen explains."""
    cards = store.cards()
    return [
        _equation(store, account, mine)
        for account in store.bank_accounts()
        if (mine := [c for c in cards if c["account_id"] == account["id"]])
    ]


def bank_balances(store: Store) -> list[BalanceEquation]:
    """The same equation for every bank account, cards or none: what the Summary shows."""
    cards = store.cards()
    return [
        _equation(store, a, [c for c in cards if c["account_id"] == a["id"]])
        for a in store.bank_accounts()
    ]


def _equation(
    store: Store, account: dict[str, Any], mine: list[dict[str, Any]]
) -> BalanceEquation:
    unsettled = sum(_unsettled(store, c) for c in mine if c["kind"] == "credit")
    flows = [store.card_flows(c["id"]) for c in mine if c["kind"] == "virtual"]
    loaded = sum(f["loaded"] for f in flows)
    spent = sum(f["spent"] for f in flows)
    left = sum(c["opening_cents"] for c in mine if c["kind"] == "virtual")
    left += loaded - spent
    balances = store.balances(account["id"])
    bank, system = balances["bank"], int(balances["system"] or 0)
    return BalanceEquation(
        account=str(account["name"]),
        bank_balance_cents=bank,
        unsettled_cents=unsettled,
        loaded_cents=loaded,
        spent_cents=spent,
        left_cents=left,
        system_balance_cents=system,
        holds=bank is not None and bank - unsettled + left == system,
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
