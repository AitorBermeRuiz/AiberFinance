"""The built-in rules for a statement line (spec: Proposing an expense): what each does is
code, and deleting the rule's row turns it off. They confirm: the line skips the Inbox."""

import re
import unicodedata
from typing import Any

from aiberfinance.rules.proposals import Proposal
from aiberfinance.store import Store


def propose_built_in(store: Store, line: dict[str, Any]) -> Proposal | None:
    """A cash machine line is a transfer with Efectivo; a sent Bizum whose memo names
    exactly one category is an expense in it; a line that cancels an expense of the same
    merchant and day is its refund. None when no built-in rule applies."""
    made = line["movement"]
    cash = store.cash_account()
    if made["cash"] and cash and (rule := store.built_in_rule("atm")):
        return Proposal(None, "built_in", other_account_id=cash, rule_id=rule)
    if (
        made["bizum_sent"]
        and made["memo"]
        and (rule := store.built_in_rule("category_in_memo"))
    ):
        categories = [c["name"] for c in store.categories() if c["kind"] == "expense"]
        if category := _category_named(made["memo"], categories):
            return Proposal(category, "built_in", rule_id=rule)
    merchant = made["merchant"] or made["memo"]
    if line["amount_cents"] > 0 and merchant:
        expense = store.cancelled_expense(
            line["account_id"], merchant, line["amount_cents"], made["day"]
        )
        if expense is not None:
            return Proposal(None, "built_in", refund_of=expense)
    return None


def _category_named(memo: str, categories: list[str]) -> str | None:
    """The one category whose words are all in the memo, side by side: whole words, in
    any case and without accents, so an abbreviation names none."""
    words = _words(memo)
    named = [c for c in categories if _contains(words, _words(c))]
    return named[0] if len(named) == 1 else None


def _words(text: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", text.casefold())
    return re.findall(r"\w+", "".join(c for c in plain if not unicodedata.combining(c)))


def _contains(words: list[str], sought: list[str]) -> bool:
    return any(words[i : i + len(sought)] == sought for i in range(len(words)))
