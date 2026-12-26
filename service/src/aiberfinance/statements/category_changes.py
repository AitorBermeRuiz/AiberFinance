"""What an upload changes of what each expense category spent."""

from aiberfinance.statements.schemas import CategoryChanged
from aiberfinance.store import Store


def spent_by_month(store: Store, months: list[str]) -> dict[tuple[str, str], int]:
    """What each expense category spent in each of the months."""
    return {
        (month, spent["category"]): spent["spent_cents"]
        for month in months
        for spent in store.spent_by_category(month)
    }


def categories_changed_since(
    store: Store, months: list[str], before: dict[tuple[str, str], int]
) -> list[CategoryChanged]:
    """What changed since before, and the caps it went past."""
    changed = []
    for (month, category), after in sorted(spent_by_month(store, months).items()):
        was = before.get((month, category), 0)
        if after == was:
            continue
        cap = store.caps(month).get(category)
        changed.append(
            CategoryChanged(
                month=month,
                category=category,
                before_cents=was,
                after_cents=after,
                over_cap_cents=after - cap
                if cap is not None and was <= cap < after
                else None,
            )
        )
    return changed
