"""Text trimming: cuts account, card, tax id and mandate numbers from a text before it
is stored (ADR 0009). Every place that stores a bank's text goes through trim().

Its output must never change: statement lines are recognised by their trimmed text,
so a different cut would re-import old lines as new.
"""

import re

_LONG_NUMBER_DIGITS = 10  # cards 16, IBANs and CCCs 20+, contracts and loans 11+
# Label and reference go together: a label left behind would take the next word with
# a digit for another reference on the next pass. A reference always holds a digit.
_MANDATE = re.compile(r"\bREF\.?\s*MANDATO:?\s*\S*\d\S*", re.IGNORECASE)
_TAX_ID = re.compile(
    r"\b(?:\d{2}\.?\d{3}\.?\d{3}[- ]?[A-Z]"  # NIF, also 00.000.000-T and 00000000 T
    r"|[XYZ]-?\d{7}-?[A-Z]"  # NIE
    r"|[ABCDEFGHJNPQRSUVW]-?\d{7}[0-9A-J])\b",  # CIF
    re.IGNORECASE,  # a contact or a memo is typed by a person
)
# Digit groups of two or more joined by single spaces, after an optional IBAN country
# prefix; a lone digit never joins, so "...9010 2" keeps its "2". A group that is part
# of an amount, a date or a time ("25,00", "03/11/2026", "13:45"), on either side,
# never joins either, and groups are taken whole (possessive), so the rule cannot split
# one to make it fit. Letters written right against the number do not shield it, and
# they stay: "REF00001111222" keeps "REF", which a rule on the merchant may look for.
# A "+" in front goes with it: a merchant may write its phone number in its name.
_GROUP = r"(?<!\d[.,:/-])\d{2,}+(?![.,:/-]\d)"
_NUMBER = re.compile(rf"(?:\b[A-Z]{{2}}\d{{2}} ?|(?<!\d)\+?){_GROUP}(?: {_GROUP})*")
# A word whose digits are split by letters and add up to a long number goes whole,
# before _NUMBER can take only its longest run: a bank writes a mandate reference in
# two words, the second like "0000111A222333".
_WORD_WITH_SPLIT_DIGITS = re.compile(r"\w*\d[^\W\d]+\d\w*")


def trim(text: str) -> str:
    # Until nothing changes: a cut can bring two short numbers together into a long one,
    # and trimming a trimmed text must give it back as it is.
    while (trimmed := _cut_once(text)) != text:
        text = trimmed
    return text


def trimmed(text: str | None) -> str | None:
    """The text trimmed, or None when nothing is left of it."""
    return trim(text or "") or None


def _cut_once(text: str) -> str:
    text = _MANDATE.sub("", text)
    text = _TAX_ID.sub("", text)
    text = _WORD_WITH_SPLIT_DIGITS.sub(_cut_if_long, text)
    text = _NUMBER.sub(_cut_if_long, text)
    return " ".join(text.split())


def _cut_if_long(match: re.Match[str]) -> str:
    number = match.group()
    return "" if sum(c.isdigit() for c in number) >= _LONG_NUMBER_DIGITS else number
