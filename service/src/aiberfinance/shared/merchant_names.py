"""The names in a bank's merchant text, and whether a payment's memo writes one."""

import re
import unicodedata
from collections.abc import Callable, Iterable
from typing import Any

# A shorter word is one letter away from too many others: "copas" and "ROPAS".
_MISSPELLED_FROM = 6


def merchant_name(merchant: str) -> str:
    """The words of a bank's merchant text that name the merchant, as written: the first
    word and, if it is made of letters only after the '*' that follows a payment
    service, the next one that is not an article or a preposition, without the country
    code a card notice ends with. What varies between charges comes later: the city, or
    a reference, a phone number or a web address, which also end the name when they
    come second. The name is contained in every charge's text, so a rule can look for
    it: stored texts are trimmed, which leaves their words one space apart."""
    first, *rest = merchant.split()
    if rest and len(rest[-1]) == 2 and rest[-1].isalpha():
        rest.pop()  # the country code
    for index, word in enumerate(rest):
        if word.upper() not in _LINKING_WORDS:
            named = word.lstrip("*").isalpha()
            return " ".join([first, *rest[: index + 1]]) if named else first
    return first


def merchant_key(merchant: str) -> tuple[str, ...]:
    """Two charges are at the same merchant when their names share the words that are
    not an article or a preposition, in any case and without the '*'."""
    first, *rest = merchant_name(merchant).upper().split()
    return (first, *(w.lstrip("*") for w in rest if w not in _LINKING_WORDS))


# "PANADERIA LA ESPIGA" and "PANADERIA LA ROSA" are two bakeries.
_LINKING_WORDS = {"DE", "DEL", "EL", "LA", "LAS", "LOS"}


def names_of(merchant: str, rules: Iterable[dict[str, Any]]) -> list[str]:
    """What a memo may call the merchant: its name, and the display name of each expense
    rule for it."""
    return [merchant_name(merchant)] + [
        r["display_name"]
        for r in rules
        # An income or refund rule's text is a contact, and its display name no merchant's.
        if r["kind"] == "expense"
        and r["display_name"]
        and r["match_text"].casefold() in merchant.casefold()
    ]


def memo_spells(memo: str, names: Iterable[str]) -> bool:
    """A word of the memo starts a word of a name ("cine" names "CINES EJEMPLO")."""
    return _any_pair(memo, names, lambda written, word: word.startswith(written))


def memo_misspells(memo: str, names: Iterable[str]) -> bool:
    """A word of the memo is a whole word of a name with one letter wrong, missing or
    left over, or two next to each other swapped ("Muisca" names "MUSICA EJEMPLO")."""
    return _any_pair(
        memo,
        names,
        lambda written, word: (
            len(word) >= _MISSPELLED_FROM and _one_slip(written, word)
        ),
    )


def _any_pair(
    memo: str, names: Iterable[str], alike: Callable[[str, str], bool]
) -> bool:
    written = {w for w in _words(memo) if w.upper() not in _LINKING_WORDS}
    return any(
        alike(w, word) for name in names for word in _words(name) for w in written
    )


def _words(text: str) -> list[str]:
    """The words of three characters or more that are not a number, in lower case and
    without accents: bank texts come in capitals without them."""
    plain = unicodedata.normalize("NFD", text.casefold())
    plain = plain.encode("ascii", "ignore").decode()
    return [
        w for w in re.findall(r"[a-z0-9]+", plain) if len(w) >= 3 and not w.isdigit()
    ]


def _one_slip(written: str, word: str) -> bool:
    """One letter changed, missing or left over, or two neighbours swapped."""
    same = 0
    while same < min(len(written), len(word)) and written[same] == word[same]:
        same += 1
    a, b = written[same:], word[same:]
    return (
        a[1:] == b[1:]
        or a == b[1:]
        or a[1:] == b
        or (a[:2] == b[:2][::-1] and a[2:] == b[2:])
    )
