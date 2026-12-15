"""Runs the notice reader and the text trimming over the private samples: counts only.

For after a change to the reader or to trim, on the machine that holds the samples. It
prints how many, never a sample's text nor a digit of one, so its output can be shared.
"""

import re
import sys
from collections import Counter
from datetime import datetime

from private_samples import FOLDER, emails, notices, sample_texts

from aiberfinance.notice_reader import (
    AdvanceNotice,
    NoticeMovement,
    read_email,
    read_notice,
)
from aiberfinance.trimming import trim

_LONG_NUMBER = re.compile(r"\d{10,}")  # what trim must never leave
_AMOUNT = re.compile(r"\d,\d{2}\b")


def kind(movement: NoticeMovement | AdvanceNotice) -> str:
    """The kind of notice a movement was read from, told by what it brings."""
    if isinstance(movement, AdvanceNotice):
        return "direct debit advance notice"
    if movement.card_last4:
        return "card purchase" if movement.amount_cents < 0 else "refund to a card"
    if movement.contact:
        return "received Bizum"
    if movement.merchant:
        return "Bizum purchase"
    return "transfer made" if movement.amount_cents < 0 else "received transfer"


def main() -> int:
    if not FOLDER.is_dir():
        print("No .scratch/ here: the private samples live on the owner's machine.")
        return 0
    now = datetime.now()  # only dates a notice that writes no year; nothing is kept
    kinds: Counter[str] = Counter()
    unread = unread_with_amount = 0
    for notice in notices():
        if movement := read_notice(notice, now):
            kinds[kind(movement)] += 1
        else:
            unread += 1
            unread_with_amount += bool(_AMOUNT.search(notice))
    print(f"Notices: {kinds.total() + unread} different")
    for name, count in sorted(kinds.items()):
        print(f"  read as a {name}: {count}")
    # The reader gives nothing both for a notice that is no movement and for one it
    # does not understand; one that holds an amount is the likelier to be a movement.
    print(
        f"  read as nothing: {unread}, {unread_with_amount} of them holding an amount"
    )
    bodies = emails()
    made = sum(read_email(body, now) is not None for body in bodies)
    print(f"CaixaBank emails: {len(bodies)}, {made} of them read as a transfer made")

    trimmed = [trim(text) for _, text in sample_texts()]
    print(f"Texts: {len(trimmed)}")
    survive = sum(bool(_LONG_NUMBER.search(text)) for text in trimmed)
    print(f"  keep a run of 10 or more digits after trim: {survive}")
    print(f"  change when trimmed twice: {sum(trim(text) != text for text in trimmed)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
