"""Proposing an incoming payment: the steps of the spec's order, the first that applies."""

import re
from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import partial
from typing import Any

from aiberfinance.ai.port import (
    AI,
    AIUnavailable,
    CandidateExpense,
    RefundQuestion,
    ask_refund,
)
from aiberfinance.movements.splitting import split_payment
from aiberfinance.rules.proposals import OTROS_INGRESOS, Proposal
from aiberfinance.shared.merchant_names import (
    memo_misspells,
    memo_spells,
    merchant_key,
    names_of,
)
from aiberfinance.store import Store
from aiberfinance.store.movements import AI_BASES
from aiberfinance.store.pay_back import EARLY_DAYS

# How many days before a payment that says nothing its expense is guessed.
GUESS_DAYS = 3


def propose_incoming_payment(
    store: Store,
    *,
    day: date,
    amount_cents: int,
    time: str | None = None,
    merchant: str | None = None,
    memo: str | None = None,
    contact: str | None = None,
    ai: AI | None = None,
    received_transfer_in: int | None = None,
) -> Proposal:
    """The first step that applies, in order; Otros ingresos when none does. time,
    when known, leaves out the expenses after the payment. merchant: the shop that gives
    the money back, when one does. The AI is asked every time:
    when the code proposes, the AI's answer is logged beside it if it differs. Only a
    rule that confirms the payment alone, and a received transfer with no sender, are
    not asked about. received_transfer_in: the account such a transfer entered."""
    if received_transfer_in is not None:  # step 1
        others = [
            a["id"]
            for a in store.accounts()
            if a["kind"] == "bank" and a["id"] != received_transfer_in
        ]
        # With no one other bank, nothing says where it came from: the order goes on.
        if len(others) == 1:
            return _expected_refund_owed_exactly(store, day, amount_cents) or Proposal(
                None, "received_transfer", other_account_id=others[0]
            )
    ruled = _contact_rule(store, day, amount_cents, contact)
    if ruled and ruled.basis == "rule":
        return ruled
    question = RefundQuestion(
        contact=contact,
        memo=memo,
        amount_cents=amount_cents,
        date=day,
        time=time,
        expenses=tuple(
            CandidateExpense(
                id=e["id"],
                merchant=e["merchant"],
                memo=e["memo"],
                category=e["category"],
                date=date.fromisoformat(e["date"]),
                time=e["time"],
                remaining_cents=e["remaining_cents"],
            )
            for e in _expenses_before(store, day, time)
            if e["remaining_cents"] > 0
        ),
    )
    ai_failed = False
    try:
        answer = ask_refund(ai, question)
    except AIUnavailable:
        answer, ai_failed = None, True
    if answer and not store.fit_in_their_categories([*answer]):
        answer = None  # each part has room in its expense, not all in their category
    by_ai = None if answer is None else _ais_proposal(answer, amount_cents)
    steps: list[Callable[[Store, date, int], Proposal | None]] = [
        lambda *_: ruled,
        _expected_refund_owed_exactly,
    ]
    if _memo_amounts_sum(memo, amount_cents):  # a split written by who pays
        steps += [
            lambda *_: by_ai and by_ai._replace(basis="memo_amounts"),
            partial(_consecutive_expenses, time=time),
        ]
    elif merchant:  # a shop gives back its own purchases, never another's
        steps.append(partial(_same_merchant, merchant=merchant))
    else:
        steps += [
            partial(_memo_names_a_merchant, memo=memo),
            partial(_contact_memory, contact=contact),
            _expected_refund_it_fits,
            partial(_consecutive_expenses, time=time, only_recent=not memo),
            lambda *_: by_ai,
        ]
        if not memo:  # nothing it says rules the latest expense out
            steps.append(_latest_expense_it_fits)
    steps.append(_unknown_expense)
    proposal = next(
        (p for step in steps if (p := step(store, day, amount_cents))),
        OTROS_INGRESOS,
    )
    if (
        by_ai is None
        or proposal.basis in AI_BASES
        or _as_parts(proposal, amount_cents) == _as_parts(by_ai, amount_cents)
        # "not a refund" names no income category: any income the code proposed agrees
        or (
            answer == []
            and proposal.refund_category is None
            and all(e is None for e, _, _ in _as_parts(proposal, 0))
        )
    ):
        return proposal._replace(ai_failed=ai_failed)
    return proposal._replace(ai_parts=by_ai.parts or [(by_ai.refund_of, amount_cents)])


def _ais_proposal(answer: list[tuple[int, int]], amount_cents: int) -> Proposal:
    """The AI's parts as a proposal: what they leave of the payment is income."""
    if not answer:  # not a refund
        return Proposal(OTROS_INGRESOS.category, "ai")
    (expense, cents), *more = answer
    if not more and cents == amount_cents:
        return Proposal(None, "ai", refund_of=expense)
    rest = amount_cents - sum(cents for _, cents in answer)
    parts: list[tuple[int | None, int]] = [*answer, *([(None, rest)] if rest else [])]
    return Proposal(OTROS_INGRESOS.category, "ai_split", parts=parts)


def _as_parts(
    proposal: Proposal, amount_cents: int
) -> set[tuple[int | None, str | None, int]]:
    """(expense id, category, cents) of each split the proposal makes."""
    parts = proposal.parts or [(proposal.refund_of, amount_cents)]
    category = proposal.refund_category or proposal.category
    return {(e, None if e else category, cents) for e, cents in parts}


def _memo_amounts_sum(memo: str | None, amount_cents: int) -> bool:
    """The memo writes two amounts or more that sum the payment ("29,58 cena 11,79
    copas")."""
    amounts = re.findall(r"\d+(?:[.,]\d{1,2})?", memo or "")
    total = sum(Decimal(a.replace(",", ".")) for a in amounts)
    return len(amounts) > 1 and total * 100 == amount_cents


def _contact_rule(
    store: Store, day: date, amount_cents: int, contact: str | None
) -> Proposal | None:
    """Step 2: the owner's income or refund rule for the contact."""
    rule = store.incoming_rule(contact, amount_cents) if contact else None
    return None if rule is None else rule_proposal(store, rule, day, amount_cents)


def rule_proposal(
    store: Store,
    rule: dict[str, Any],
    day: date,
    amount_cents: int,
) -> Proposal:
    """What an income or refund rule (its id, kind, category, asset_id and
    refund_merchant) gives a payment. A refund rule pays back the latest expense at
    its merchant the payment fits in, else the earliest after it, else waits for it in
    Otros ingresos. An income
    rule settles first what the expenses of its asset are still owed of their
    expected refunds, oldest first, and the rest is its income."""
    if rule["kind"] == "refund":
        merchant = rule["refund_merchant"].casefold()
        expense = next(
            (
                e
                for read in (
                    store.refund_candidates,
                    store.refund_candidates_after,
                )
                for e in read(day, amount_cents)
                if e["merchant"] and merchant in e["merchant"].casefold()
            ),
            None,
        )
        if expense is None:
            return OTROS_INGRESOS._replace(basis="rule_waiting", rule_id=rule["id"])
        return Proposal(None, "rule", refund_of=expense["id"], rule_id=rule["id"])
    proposal = Proposal(
        rule["category"], "rule", rule_id=rule["id"], asset_id=rule["asset_id"]
    )
    owed = (
        store.owed_refunds_of_asset(rule["asset_id"], day) if rule["asset_id"] else []
    )
    parts: list[tuple[int | None, int]] = []
    rest = amount_cents
    taken: dict[tuple[int, str], int] = {}  # of each category's month
    for expense in owed:
        key = expense["category_id"], expense["month"]
        left = expense["category_left_cents"] - taken.get(key, 0)
        cents = min(expense["owed_cents"], rest, left)
        if cents <= 0:
            continue
        parts.append((expense["id"], cents))
        taken[key] = taken.get(key, 0) + cents
        rest -= cents
    if not parts:
        return proposal
    if rest:
        parts.append((None, rest))
    return proposal._replace(basis="rule_expected", parts=parts)


def _expected_refund_owed_exactly(
    store: Store, day: date, amount_cents: int
) -> Proposal | None:
    """Step 3: an expense marked expected refund that is still owed exactly the
    payment."""
    return _refund_of_the_first(
        "expected_exact",
        (
            expense
            for expense in store.refund_candidates(day, amount_cents)
            if expense["owed_cents"] == amount_cents
        ),
    )


def _same_merchant(
    store: Store, day: date, amount_cents: int, merchant: str
) -> Proposal | None:
    """Step 4 of a refund from a shop: the latest expense there the payment fits in."""
    return _latest_at_merchant("same_merchant", store, day, amount_cents, merchant)


def _memo_names_a_merchant(
    store: Store, day: date, amount_cents: int, memo: str | None
) -> Proposal | None:
    """Step 4: the latest expense the payment fits in whose merchant the memo names,
    else the earliest of the few days after it: who pays may do it before the charge. A
    misspelled name counts only when the memo spells the merchant of none of those
    expenses, even one with no room left."""
    if not memo:
        return None
    rules = store.rules()

    def named_in(
        written_in: Callable[[str, list[str]], bool], cents: int
    ) -> Iterable[dict[str, Any]]:
        return (
            expense
            for read in (
                store.refund_candidates,
                partial(store.refund_candidates_after, days=EARLY_DAYS),
            )
            for expense in read(day, cents)
            if expense["merchant"]
            and written_in(memo, names_of(expense["merchant"], rules))
        )

    spelled = any(named_in(memo_spells, 0))
    return _refund_of_the_first(
        "memo_merchant",
        named_in(memo_spells if spelled else memo_misspells, amount_cents),
    )


def _contact_memory(
    store: Store, day: date, amount_cents: int, contact: str | None
) -> Proposal | None:
    """Step 5: where the owner confirmed the last payment of this amount from the
    contact: the same income category, the refund of the same expense category if it
    has that much left in the month, or that of the latest expense the payment fits in
    at the same merchant."""
    splits = store.confirmed_payment_splits(contact, amount_cents) if contact else []
    if len(splits) != 1:  # never paid it, or split: no one place to remember
        return None
    kind, category, merchant = splits[0]
    if category is not None:
        month = day.strftime("%Y-%m")
        if kind == "refund":
            if store.category_left(category, month) < amount_cents:
                return None
            return Proposal(None, "contact_memory", refund_category=category)
        return Proposal(category, "contact_memory")
    if merchant is None:  # its expense has no merchant, or is gone
        return None
    return _latest_at_merchant("contact_memory", store, day, amount_cents, merchant)


def _latest_at_merchant(
    basis: str, store: Store, day: date, amount_cents: int, merchant: str
) -> Proposal | None:
    key = merchant_key(merchant)
    return _refund_of_the_first(
        basis,
        (
            expense
            for expense in store.refund_candidates(day, amount_cents)
            if expense["merchant"] and merchant_key(expense["merchant"]) == key
        ),
    )


def _expected_refund_it_fits(
    store: Store, day: date, amount_cents: int
) -> Proposal | None:
    """Step 6: another expense marked expected refund, when the payment fits in what
    it is still owed. Never an asset's expense: only its tenant's rule settles those."""
    return _refund_of_the_first(
        "expected",
        (
            expense
            for expense in store.refund_candidates(day, amount_cents)
            if (expense["owed_cents"] or 0) >= amount_cents and not expense["of_asset"]
        ),
    )


def _consecutive_expenses(
    store: Store,
    day: date,
    amount_cents: int,
    time: str | None,
    *,
    only_recent: bool = False,
) -> Proposal | None:
    """Step 7: from the last expense of 5 € or more before the payment, back through those of its category
    with 3 hours or less between one and the next; a cheaper one neither joins nor
    cuts. When the payment does not fit in the last but fits in what they all have
    left, split among them as the owner's split would. only_recent: the last must be of the
    days a payment that says nothing is guessed in."""
    before = _expenses_before(store, day, time)
    expenses = [e for e in before if e["cost_cents"] >= 500]
    # A cheaper last expense the payment fits in also lets the order go on.
    if not expenses or any(
        e["remaining_cents"] >= amount_cents for e in (before[0], expenses[0])
    ):
        # Nothing before it, or it fits in the last: the order goes on, so the AI and
        # the guess decide, as the prototype did. This step splits.
        return None
    if only_recent and expenses[0]["date"] < _guessed_since(day):
        return None
    consecutive = expenses[:1]
    for earlier in expenses[1:]:
        later = consecutive[-1]
        joined = (
            earlier["category"] == later["category"]
            # with no time, nothing says how far apart they are
            and earlier["time"] is not None
            and later["time"] is not None
            and _moment(later) - _moment(earlier) <= timedelta(hours=3)
        )
        if not joined:
            break
        consecutive.append(earlier)
    consecutive = [e for e in consecutive if e["remaining_cents"] > 0]
    if (
        len(consecutive) < 2
        or sum(e["remaining_cents"] for e in consecutive) < amount_cents
    ):
        return None
    parts = split_payment(amount_cents, consecutive, {})
    if not store.fit_in_their_categories(parts):
        return None
    return Proposal(OTROS_INGRESOS.category, "series", parts=parts)


def _expenses_before(store: Store, day: date, time: str | None) -> list[dict[str, Any]]:
    """The expenses of the 30 days up to the payment, the latest first."""
    return [
        e
        for e in store.recent_expenses(day)
        # the same day, a later time: it came after the payment
        if not (e["date"] == day.isoformat() and time and (e["time"] or "") > time)
    ]


def _moment(expense: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(f"{expense['date']}T{expense['time']}")


def _guessed_since(day: date) -> str:
    """The first day whose expenses are guessed for a payment that says nothing."""
    return (day - timedelta(days=GUESS_DAYS)).isoformat()


def _latest_expense_it_fits(
    store: Store, day: date, amount_cents: int
) -> Proposal | None:
    """Step 9: a guess, the most recent expense of the last days the payment fits in."""
    since = _guessed_since(day)
    return _refund_of_the_first(
        "search",
        (
            expense
            for expense in store.recent_expenses(day)
            if expense["date"] >= since and expense["remaining_cents"] >= amount_cents
        ),
    )


def _unknown_expense(store: Store, day: date, amount_cents: int) -> Proposal | None:
    """Step 10: some expense has room for the payment and nothing says which one it pays
    back, so the owner chooses. With no such expense, the order ends."""
    if not store.refund_candidates(day, amount_cents):
        return None
    return OTROS_INGRESOS._replace(basis="unknown_expense")


def _refund_of_the_first(
    basis: str, expenses: Iterable[dict[str, Any]]
) -> Proposal | None:
    """The refund of the first of those expenses, which come in order of preference."""
    expense = next(iter(expenses), None)
    return Proposal(None, basis, refund_of=expense["id"]) if expense else None
