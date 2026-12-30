"""Splitting an incoming payment into parts: the arithmetic, in integer cents."""

from typing import Any


def split_payment(
    amount_cents: int, ticked: list[dict[str, Any]], typed: dict[int, int]
) -> list[tuple[int | None, int]]:
    """The parts of a payment among the ticked expenses, the latest first, each
    (expense id, cents), and what is not assigned as (None, cents): income. Each typed
    amount is its expense's part, up to what it has left (remaining_cents); of the
    rest, first what the untyped expenses are owed (owed_cents), the oldest first, and
    then the others in proportion to what each has left, never more. Typed amounts
    over the payment leave no rest, and the parts sum more than the payment. Expenses of
    one category and month (category_month) never get more together than it has left
    (category_left_cents), when that is known."""
    room = {
        e["category_month"]: e["category_left_cents"]
        for e in ticked
        if e.get("category_left_cents") is not None
    }
    shares: dict[int, int] = {}

    def pay_back(expense: dict[str, Any], cents: int) -> None:
        of = expense.get("category_month")
        shares[expense["id"]] = min(cents, room.get(of, cents))
        if of in room:
            room[of] -= shares[expense["id"]]

    for expense in ticked:
        if expense["id"] in typed:
            pay_back(expense, min(typed[expense["id"]], expense["remaining_cents"]))
    excess = sum(typed.values()) - sum(shares.values())
    rest = max(amount_cents - sum(typed.values()), 0)
    for expense in reversed(ticked):
        if expense["id"] not in shares and expense["owed_cents"]:
            pay_back(expense, min(rest, expense["owed_cents"]))
            rest -= shares[expense["id"]]
    others = [expense for expense in ticked if expense["id"] not in shares]
    in_proportion = _in_proportion(rest, _left_together(others, room))
    shares |= {e["id"]: share for e, share in zip(others, in_proportion, strict=True)}
    parts: list[tuple[int | None, int]] = [(e["id"], shares[e["id"]]) for e in ticked]
    parts.append((None, excess + rest - sum(in_proportion)))
    return [part for part in parts if part[1] > 0]


def _left_together(expenses: list[dict[str, Any]], room: dict[str, int]) -> list[int]:
    """What each expense has left, once those of a category share the room it has."""
    left = [e["remaining_cents"] for e in expenses]
    for of, cents in room.items():
        same = [i for i, e in enumerate(expenses) if e.get("category_month") == of]
        shared = _in_proportion(cents, [left[i] for i in same])
        for i, share in zip(same, shared, strict=True):
            left[i] = share
    return left


def _in_proportion(cents: int, weights: list[int]) -> list[int]:
    """cents shared in proportion to the weights, up to their sum: each share rounded
    down, the missing cents one each to the largest fractions, the first on a tie."""
    total = sum(weights)
    if total == 0:  # ticked expenses with nothing left
        return [0] * len(weights)
    cents = min(cents, total)
    exact = [divmod(cents * weight, total) for weight in weights]
    shares = [whole for whole, _ in exact]
    missing = cents - sum(shares)
    # sorted is stable: equal fractions keep their order.
    for i in sorted(range(len(exact)), key=lambda i: -exact[i][1])[:missing]:
        shares[i] += 1
    return shares
