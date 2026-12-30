"""Reconciliation: per bank account, whether a month's statements and movements agree.
A month is squared when all four checks pass; it is computed on every read, so it is lost
the moment something in the month changes."""

from datetime import date, timedelta
from typing import Any

from aiberfinance.statements.schemas import (
    AccountReconciliation,
    BalanceEquation,
    CardReconciliation,
    CorrectedAmount,
    LineToJoin,
    LineWithoutMovement,
    MissingStretch,
    MovementWithoutLine,
    Reconciliation,
)
from aiberfinance.store import Store


def read_reconciliation(store: Store, month: str) -> Reconciliation:
    # Days as 'YYYY-MM-DD' text, not dates: the API accepts any four-digit year.
    year, number = int(month[:4]), int(month[5:])
    first = f"{month}-01"
    # A month of the old spreadsheet is never squared: there is nothing to check.
    sheets = store.is_sheets_month(month)
    next_month = f"{year + (number == 12):04d}-{number % 12 + 1:02d}"
    return Reconciliation(
        month=month,
        sheets=sheets,
        accounts=[]
        if sheets
        else [
            _reconcile(store, account, first, next_month)
            for account in store.bank_accounts()
        ],
        cards=[]
        if sheets
        else [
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
    return min(
        (day for day in _uploaded_until_days(store) if day is not None), default=None
    )


def statements_missing(store: Store, day: date) -> bool:
    """Whether some bank account or credit card has no upload that covers up to the day:
    what only its statement brings may not be in yet."""
    return any(
        (reached or "") < day.isoformat() for reached in _uploaded_until_days(store)
    )


def _uploaded_until_days(store: Store) -> list[str | None]:
    """The day the latest upload of each bank account and credit card, all that have
    statements, covers up to; None for one with no upload."""
    credit_cards = [c for c in store.cards() if c["kind"] == "credit"]
    return [x["uploaded_until"] for x in [*store.bank_accounts(), *credit_cards]]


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
    returned = sum(f["returned"] for f in flows)
    spent = sum(f["spent"] for f in flows)
    left = sum(c["opening_cents"] for c in mine if c["kind"] == "virtual")
    left += loaded - returned - spent
    balances = store.balances(account["id"])
    bank, system = balances["bank"], int(balances["system"] or 0)
    return BalanceEquation(
        account=str(account["name"]),
        bank_balance_cents=bank,
        unsettled_cents=unsettled,
        loaded_cents=loaded,
        returned_cents=returned,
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
