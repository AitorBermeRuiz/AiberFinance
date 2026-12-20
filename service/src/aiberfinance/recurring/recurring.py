"""Recurring payments: expense rules with a frequency, and what is expected of them month
by month. An expected payment is computed, never stored, and is never a movement."""

from calendar import monthrange
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from aiberfinance.ai.port import AI
from aiberfinance.changes.schemas import Change
from aiberfinance.movements.movements import read_movement
from aiberfinance.rules.rules import (
    InvalidRule,
    NoSuchRule,
    read_rule,
    save_rule,
    suggest_rule,
)
from aiberfinance.rules.schemas import NewRule, RuleChange
from aiberfinance.shared.bounds import PositiveCents
from aiberfinance.store import Store
from aiberfinance.store.rules import Recurrence

Frequency = Literal["monthly", "yearly"]
BOUNDARY_DAYS = 7  # a charge this close to a due date in another month fulfils it
_MISSED_AFTER_DAYS = 5  # a statement this long past the due day without the charge


class RecurringPayment(BaseModel):
    id: int  # its rule's
    display_name: str  # the owner's name for it, else the text its rule looks for
    frequency: Frequency
    month: int | None  # yearly only: the month of the year it falls in
    day: int  # of the last charge, else as written
    amount_cents: int  # of the last charge, else as written
    category: str
    account: str | None  # of the last charge, else as written
    flat: bool  # its category points to an asset: the flat's
    # This month: expected, arrived, or missed (a statement of its account covers five
    # days past its day without the charge); none for a yearly payment outside its month.
    status: Literal["expected", "arrived", "missed"] | None
    arrival_day: int | None  # the day of its charge, when it arrived
    # When it arrived with another amount than the one before it: the one before.
    previous_amount_cents: int | None = None
    # Expected this month, with the amount and day the bank's advance notice gave.
    announced: bool = False


class RecurringChange(BaseModel):
    """What an upload did to a recurring payment: it did not arrive, or it arrived with
    another amount (previous_amount_cents)."""

    month: str
    display_name: str
    amount_cents: int
    previous_amount_cents: int | None


class Stop(BaseModel):
    """«Ya no lo pago»: not expected from this month on."""

    model_config = ConfigDict(extra="forbid")

    month: str = Field(pattern=r"^[1-9]\d{3}-(0[1-9]|1[0-2])$")


class Totals(BaseModel):
    personal_cents: int
    flat_cents: int


class Recurring(BaseModel):
    month: str
    payments: list[RecurringPayment]  # the monthly ones, by day
    yearly: list[RecurringPayment]  # by their month: in no total
    totals: Totals  # of the monthly ones


class Marked(BaseModel):
    model_config = ConfigDict(extra="forbid")

    frequency: Frequency


class NewRecurring(BaseModel):
    """A payment the system has not seen yet: expected from the month it is added."""

    model_config = ConfigDict(extra="forbid")

    match_text: str = Field(min_length=1, max_length=200)  # what its charge will bring
    display_name: str | None = Field(default=None, max_length=200)
    amount_cents: PositiveCents
    frequency: Frequency
    month: int | None = Field(default=None, ge=1, le=12)
    day: int = Field(ge=1, le=31)
    category: str
    account: str


class RecurringPatch(BaseModel):
    """What changes; what it leaves out stays. A null display name clears it."""

    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, max_length=200)
    amount_cents: PositiveCents | None = None
    day: int | None = Field(default=None, ge=1, le=31)
    frequency: Frequency | None = None
    month: int | None = Field(default=None, ge=1, le=12)
    category: str | None = None
    account: str | None = None

    @model_validator(mode="after")
    def keeps_what_a_payment_needs(self) -> Self:
        if any(
            getattr(self, field) is None
            for field in self.model_fields_set
            & {"amount_cents", "day", "frequency", "category", "account"}
        ):
            raise ValueError("a recurring payment always has these")
        return self


def matching_payment(issuer: str, rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The recurring payment an advance notice from this issuer is about: the one
    whose rule text the issuer contains, the longest text when several."""
    found = [r for r in rows if r["match_text"].casefold() in issuer.casefold()]
    return max(found, key=lambda r: (len(r["match_text"]), -r["id"]), default=None)


def _announcements(
    store: Store, rows: list[dict[str, Any]]
) -> dict[int, dict[str, dict[str, Any]]]:
    """Each payment's latest advance notice by the month it announces, by payment."""
    announced: dict[int, dict[str, dict[str, Any]]] = defaultdict(dict)
    for notice in store.advance_notices():
        if payment := matching_payment(notice["issuer"], rows):
            announced[payment["id"]][notice["due_date"][:7]] = notice
    return announced


def read_recurring(store: Store, month: str) -> Recurring:
    charges: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for charge in store.recurring_charges():
        charges[charge["rule_id"]].append(charge)
    rows = store.recurring_payments()
    announced = _announcements(store, rows)
    covered = {
        a["name"]: a["uploaded_until"]
        for a in store.bank_accounts()
        if a["uploaded_until"]
    }
    payments = [
        _payment(row, charges[row["id"]], month, announced[row["id"]], covered)
        for row in rows
        if row["from_month"] <= month and (row["until_month"] or "9999-12") > month
    ]
    monthly = sorted(
        (p for p in payments if p.frequency == "monthly"), key=lambda p: p.day
    )
    yearly = sorted(
        (p for p in payments if p.frequency == "yearly"),
        key=lambda p: (p.month or 0, p.day),
    )
    return Recurring(
        month=month,
        payments=monthly,
        yearly=yearly,
        totals=Totals(
            personal_cents=sum(
                p.amount_cents for p in monthly if not p.flat and p.status != "missed"
            ),
            flat_cents=sum(
                p.amount_cents for p in monthly if p.flat and p.status != "missed"
            ),
        ),
    )


def stop_recurring(store: Store, rule_id: int, stop: Stop, now: datetime) -> Change:
    """The payment is not expected from stop.month on; earlier months stay as they
    were, and its rule keeps classifying."""
    payment = next((p for p in store.recurring_payments() if p["id"] == rule_id), None)
    if payment is None:
        raise NoSuchRule("Ese pago recurrente no existe.")
    name = payment["display_name"] or payment["match_text"]
    summary = f"Ya no pagas «{name}» desde {stop.month[5:]}/{stop.month[:4]}."
    change_id = store.stop_recurring(
        rule_id, stop.month, summary=summary, changed_at=now
    )
    if change_id is None:  # deleted between the read and the stop
        raise NoSuchRule("Ese pago recurrente no existe.")
    return Change(change_id=change_id, summary=summary)


def declared_by_uploads(
    store: Store, months: list[str], before: dict[str, Recurring]
) -> tuple[list[RecurringChange], list[RecurringChange]]:
    """What the store now says of these months against how it read before: the payments
    that became missed, and those that arrived with another amount."""
    missed, changed = [], []
    for month in months:
        was = {p.id: p for p in before[month].payments + before[month].yearly}
        now = read_recurring(store, month)
        for p in now.payments + now.yearly:
            earlier = was.get(p.id)
            new = RecurringChange(
                month=month,
                display_name=p.display_name,
                amount_cents=p.amount_cents,
                previous_amount_cents=p.previous_amount_cents,
            )
            if p.status == "missed" and (earlier is None or earlier.status != "missed"):
                missed.append(new)
            elif (
                p.status == "arrived"
                and p.previous_amount_cents is not None
                and (
                    earlier is None
                    or earlier.status != "arrived"
                    or earlier.amount_cents != p.amount_cents
                )
            ):
                changed.append(new)
    return missed, changed


def mark_recurring(
    store: Store, movement_id: int, marked: Marked, now: datetime, ai: AI | None
) -> RuleChange:
    """Make the expense's rule a recurring payment, creating the rule as «Añadir regla»
    does when the merchant has none. Amount, day, account and month come from the
    expense; the month it fell in is the first one the payment is expected."""
    movement = read_movement(store, movement_id)
    suggestion = suggest_rule(store, movement_id, None)  # refuses what has no bank text
    assert movement.merchant is not None  # suggest_rule refused otherwise
    return mark_rule(
        store,
        movement.merchant,
        NewRule(match_text=suggestion.match_text, category=suggestion.category),
        marked.frequency,
        movement.date,
        -movement.amount_cents,
        movement.account,
        now,
        ai,
    )


def mark_rule(
    store: Store,
    bank_text: str,
    new_rule: NewRule,
    frequency: Frequency,
    day: str,
    cost: int,
    account: str,
    now: datetime,
    ai: AI | None,
) -> RuleChange:
    """Make the rule that classifies a charge of bank_text a recurring payment, or
    create new_rule when none does. day is the charge's (or announced) date: its day,
    its month for a yearly payment, and the first month the payment is expected."""
    found = store.expense_rule(bank_text, cost)
    rule = read_rule(store, found[0]) if found else None
    running = rule is not None and any(
        p["id"] == rule.id and p["until_month"] is None
        for p in store.recurring_payments()
    )
    return save_rule(
        store,
        found[0] if found else None,
        rule.model_dump() if rule else new_rule.model_dump(),
        "Marcado",
        now,
        ai,
        _recurrence(
            frequency,
            int(day[5:7]) if frequency == "yearly" else None,
            int(day[8:]),
            cost,
            account,
            # Running already: it keeps the month it started. Otherwise (new, or stopped
            # by «Ya no lo pago») it starts, or restarts, from this charge's month.
            None if running else day[:7],
        ),
    )


def add_recurring(
    store: Store,
    new: NewRecurring,
    now: datetime,
    ai: AI | None,
) -> RuleChange:
    rule = NewRule(
        match_text=new.match_text, category=new.category, display_name=new.display_name
    )
    return save_rule(
        store,
        None,
        rule.model_dump(),
        "Añadido",
        now,
        ai,
        _recurrence(
            new.frequency,
            new.month,
            new.day,
            new.amount_cents,
            new.account,
            now.strftime("%Y-%m"),
        ),
    )


def change_recurring(
    store: Store, rule_id: int, patch: RecurringPatch, now: datetime, ai: AI | None
) -> RuleChange:
    written = next((p for p in store.recurring_payments() if p["id"] == rule_id), None)
    if written is None:
        raise NoSuchRule("Ese pago recurrente no existe.")
    given = patch.model_fields_set
    fields = read_rule(store, rule_id).model_dump() | patch.model_dump(
        include={"display_name", "category"} & given
    )
    frequency = patch.frequency or written["frequency"]
    account = patch.account or written["written_account"]
    if account is None:
        raise InvalidRule("Un pago recurrente necesita su cuenta.")
    return save_rule(
        store,
        rule_id,
        fields,
        "Cambiado",
        now,
        ai,
        _recurrence(
            frequency,
            patch.month if "month" in given else written["month"],
            patch.day or written["day"],
            patch.amount_cents or written["written_amount_cents"],
            account,
            None,  # it stays expected from the month it was first
        ),
    )


def _recurrence(
    frequency: str,
    month: int | None,
    day: int,
    amount_cents: int,
    account: str,
    from_month: str | None,
) -> Recurrence:
    if frequency == "yearly" and month is None:
        raise InvalidRule("Un pago anual necesita el mes en que cae.")
    return Recurrence(
        frequency,
        month if frequency == "yearly" else None,
        day,
        amount_cents,
        account,
        from_month,
    )


def _due_month(charge_date: str, day: int, frequency: str) -> str:
    """The month a charge fulfils: its own, unless the nearest due date of a monthly
    payment lies in a neighbouring month within seven days (the bank booked it early or
    late). shortcut: a yearly payment is never carried across a boundary."""
    own = date.fromisoformat(charge_date)
    if frequency == "yearly":
        return charge_date[:7]
    best = (abs((own - _due_date(own.year, own.month, day)).days), 0)
    for step in (-1, 1):
        year, month = divmod(own.year * 12 + own.month - 1 + step, 12)
        gap = abs((own - _due_date(year, month + 1, day)).days)
        if gap <= BOUNDARY_DAYS and (gap, 1) < best:
            best = (gap, step)
    year, month = divmod(own.year * 12 + own.month - 1 + best[1], 12)
    return f"{year:04}-{month + 1:02}"


def _fulfilled_month(
    charge: dict[str, Any], row: dict[str, Any], notices: dict[str, dict[str, Any]]
) -> str:
    """The month a charge fulfils: that of the announced date it is within a week of,
    the nearest, else the one the written day gives."""
    own = date.fromisoformat(charge["date"])
    gaps = [
        (abs((own - date.fromisoformat(n["due_date"])).days), month)
        for month, n in notices.items()
    ]
    near = min((g for g in gaps if g[0] <= BOUNDARY_DAYS), default=None)
    return near[1] if near else _due_month(charge["date"], row["day"], row["frequency"])


def _due_date(year: int, month: int, day: int) -> date:
    return date(year, month, min(day, monthrange(year, month)[1]))


def _day(
    announced: dict[str, Any] | None,
    followed: dict[str, Any] | None,
    row: dict[str, Any],
) -> int:
    if announced:
        return int(announced["due_date"][8:])
    return int(followed["date"][8:]) if followed else int(row["day"])


def _amount(
    announced: dict[str, Any] | None,
    followed: dict[str, Any] | None,
    row: dict[str, Any],
) -> int:
    if announced:
        return -int(announced["amount_cents"])
    return int(followed["amount_cents"] if followed else row["written_amount_cents"])


def _payment(
    row: dict[str, Any],
    charges: list[dict[str, Any]],
    month: str,
    notices: dict[str, dict[str, Any]],
    covered: dict[str, str],
) -> RecurringPayment:
    """Its state in month: arrived when a charge fulfils it, else expected, when the
    payment falls due in that month. Each month is fulfilled by its first charge, and
    the row describes that one charge whole. Amount, day and account follow the latest
    fulfilling charge up to the month; what the owner wrote holds until the first. A
    payment still expected takes the amount and day of this month's advance notice (the
    notices, by month); a charge within a week of an announced date fulfils its month."""
    fulfilling: dict[str, dict[str, Any]] = {}
    for charge in charges:
        fulfilling.setdefault(_fulfilled_month(charge, row, notices), charge)
    arrived = fulfilling.get(month)
    earlier = [c for m, c in fulfilling.items() if m < month]
    followed = arrived or (earlier[-1] if earlier else None)
    before = earlier[-1] if earlier else None
    previous = before["amount_cents"] if before else row["written_amount_cents"]
    due = row["frequency"] == "monthly" or row["month"] == int(month[5:])
    announced = notices.get(month) if due and not arrived else None
    account = followed["account"] if followed else row["written_account"]
    day = _day(announced, followed, row)
    status: Literal["expected", "arrived", "missed"] | None = None
    if due:
        status = "arrived" if arrived else "expected"
        due_day = _due_date(int(month[:4]), int(month[5:]), day)
        deadline = due_day + timedelta(days=_MISSED_AFTER_DAYS)
        if (
            not arrived
            and account in covered
            and deadline.isoformat() <= covered[account]
        ):
            status = "missed"
    return RecurringPayment(
        id=row["id"],
        display_name=row["display_name"] or row["match_text"],
        frequency=row["frequency"],
        month=row["month"],
        day=day,
        amount_cents=_amount(announced, followed, row),
        announced=announced is not None,
        previous_amount_cents=(
            previous if arrived and previous != arrived["amount_cents"] else None
        ),
        category=row["category"],
        account=account,
        flat=bool(row["flat"]),
        status=status,
        arrival_day=int(arrived["date"][8:]) if arrived else None,
    )
