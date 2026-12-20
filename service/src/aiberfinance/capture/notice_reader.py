"""Reads the raw text of a bank notice, moved from the previous bot. Patterns, no AI.

Today it reads the five kinds of Openbank notice that are a movement, a refund to a
card in an invented shape, Openbank's advance notice of a direct debit, and CaixaBank's
alert email of a transfer made; every other text, the notices that are not a movement
included, reads to nothing.
"""

import html
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from aiberfinance.shared.bounds import MAX_CENTS

MADRID = ZoneInfo("Europe/Madrid")
# Up to 12 digits of euros, past what the store keeps: a longer run is no amount, and
# Python refuses to turn thousands of digits into a number.
_AMOUNT = r"(?P<amount>\d{1,3}(?:\.\d{3}){0,3},\d{2}|\d{1,12},\d{2})"
# The day as the notice writes it, and a time that exists.
_WHEN = r"el (?P<day>\S+) (?P<time>(?:[01]\d|2[0-3]):[0-5]\d)"
_ACCOUNT = r"\*+\d{4}"  # the account's last digits: read past, never kept
_MORE_INFO = r"(?:\. .*)?"  # what follows the movement: a phone number, settings tips

# Each kind of notice that is a movement, and its sign: -1 money out, +1 money in.
_MOVEMENTS = (
    (  # card purchase
        re.compile(
            r"^Openbank info: pago con tu tarjeta \*\*(?P<card>\d{4}) "
            rf"{_WHEN} por {_AMOUNT} EUR en (?P<merchant>.+)$"
        ),
        -1,
    ),
    (  # refund to a card
        # shortcut: invented, no real notice of one has been seen yet; it takes the
        # shape of a card purchase. Replace it with the bank's wording once one arrives.
        re.compile(
            r"^Openbank info: devolución en tu tarjeta \*\*(?P<card>\d{4}) "
            rf"{_WHEN} por {_AMOUNT} EUR de (?P<merchant>.+)$"
        ),
        +1,
    ),
    (  # Bizum purchase
        re.compile(
            r"^Te informamos de que acabas de realizar una compra con BIZUM de "
            rf"{_AMOUNT} EUR en (?P<merchant>.+)$"
        ),
        -1,
    ),
    (  # transfer made
        re.compile(
            rf"^Has realizado una transferencia inmediata por importe de {_AMOUNT} EUR "
            rf"desde tu cuenta {_ACCOUNT} {_WHEN}{_MORE_INFO}$"
        ),
        -1,
    ),
    (  # received Bizum
        re.compile(
            # " ." is the bank's dot for a contact's missing second initial.
            rf"^Has recibido un Bizum de {_AMOUNT} EUR de (?P<contact>.+?)(?: \.)? "
            r"por (?P<memo>.+)$"
        ),
        +1,
    ),
    (  # received transfer
        re.compile(
            rf"^Transferencia de {_AMOUNT} EUR recibida en tu cuenta {_ACCOUNT}"
            rf"{_MORE_INFO}$"
        ),
        +1,
    ),
)

# Openbank's advance notice of a direct debit: who will charge how much, and on which day.
_DIRECT_DEBIT_ADVANCE_NOTICE = re.compile(
    rf"^Te informamos de que recibirás un cargo por importe de {_AMOUNT} EUR de "
    rf"(?P<issuer>.+?) en tu cuenta acabada en {_ACCOUNT} el día "
    rf"(?P<day>\d{{4}}-\d{{2}}-\d{{2}}){_MORE_INFO}$"
)

# CaixaBank's alert of a transfer made, in the visible text of its email. It opens the
# email, after hidden filler: an alert quoted below another email's text is not this
# one. Its title comes first, so that no other alert is read for one.
_CAIXABANK_TRANSFER_MADE = re.compile(
    r"\W*CaixaBank te informa Aviso de transferencia "
    r"El (?P<day>\d{2}-\d{2}-\d{2}) se ha realizado un CARGO de (?P<memo>.+?) "
    rf"en la cuenta acabada en \d+ por un importe de {_AMOUNT} EUR "
    r"realizada por (?P<contact>.+?)\. Recuerda que"
)
_TAG = re.compile(r"<[^<>]*>")  # stops at the next "<": linear on malformed HTML


@dataclass(frozen=True)
class NoticeMovement:
    """The movement a notice tells of."""

    date: date
    time: str  # HH:MM
    amount_cents: int  # signed, as the store keeps it: negative = money out
    merchant: str | None = None
    contact: str | None = None
    memo: str | None = None
    card_last4: str | None = None  # the card it was paid with, if any


@dataclass(frozen=True)
class AdvanceNotice:
    """A charge the bank announces before making it: not a movement."""

    issuer: str
    amount_cents: int  # signed as the charge will be: negative
    due_date: date  # the day announced for the charge


def read_notice(
    raw_text: str, received_at: datetime
) -> NoticeMovement | AdvanceNotice | None:
    """The movement a notice tells of, or the charge it announces; None for any other
    text."""
    text = " ".join(raw_text.split()).removesuffix(".")
    for pattern, sign in _MOVEMENTS:
        if m := pattern.match(text):
            return _movement(m.groupdict(), sign, in_madrid(received_at))
    if m := _DIRECT_DEBIT_ADVANCE_NOTICE.match(text):
        due, cents = _day(m["day"], received_at), _cents(m["amount"])
        if due is not None and 0 < cents <= MAX_CENTS:
            return AdvanceNotice(m["issuer"], -cents, due)
    return None


def read_email(html_body: str, received_at: datetime) -> NoticeMovement | None:
    """The movement a CaixaBank alert email tells of, read from its HTML body; None for
    any other text."""
    shown = html_body.partition("</head>")[2]  # the head holds a title and styles
    text = " ".join(html.unescape(_TAG.sub(" ", shown)).split())
    if m := _CAIXABANK_TRANSFER_MADE.match(text):
        return _movement(m.groupdict(), -1, in_madrid(received_at))
    return None


def in_madrid(received_at: datetime) -> datetime:
    """A time without a zone is Madrid's."""
    if received_at.tzinfo is None:
        return received_at.replace(tzinfo=MADRID)
    return received_at.astimezone(MADRID)


def _movement(
    groups: dict[str, str], sign: int, received: datetime
) -> NoticeMovement | None:
    """The movement from a pattern's named groups; None for a day that does not exist
    or for an amount no movement can have: nothing, or more than the store keeps."""
    # No date or no time in the text: it happened when it arrived.
    day = _day(groups["day"], received) if "day" in groups else received.date()
    time = groups.get("time") or received.strftime("%H:%M")
    cents = _cents(groups["amount"])
    if day is None or not 0 < cents <= MAX_CENTS:
        return None
    return NoticeMovement(
        day,
        time,
        sign * cents,
        merchant=groups.get("merchant"),
        contact=groups.get("contact"),
        memo=_memo(groups.get("memo"), groups.get("contact")),
        card_last4=groups.get("card"),
    )


def _day(written: str, received: datetime) -> date | None:
    """The day a notice writes, in any of its forms ('3/11', '03/11', '2026-11-03',
    '03-11-2026', '03-11-26'); None for a day that does not exist."""
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", written):
            return date.fromisoformat(written)
        if re.fullmatch(r"\d{2}-\d{2}-\d{4}", written):
            return datetime.strptime(written, "%d-%m-%Y").date()
        if re.fullmatch(r"\d{2}-\d{2}-\d{2}", written):
            return datetime.strptime(written, "%d-%m-%y").date()
        if m := re.fullmatch(r"(\d{1,2})/(\d{1,2})", written):
            day, month = int(m[1]), int(m[2])
            # No year: a day later than the day after its arrival is from last year. One
            # day of slack, as the two clocks can disagree around midnight.
            tomorrow = received.date() + timedelta(days=1)
            year = tomorrow.year - ((month, day) > (tomorrow.month, tomorrow.day))
            return date(year, month, day)
    except ValueError:
        pass
    return None


def _memo(memo: str | None, contact: str | None) -> str | None:
    """None for the bank's ways to write an empty memo: '-', or 'Bizum de' and the
    start of the contact's name, with any case and accents."""
    if memo is None or memo == "-":
        return None
    folded = _folded(memo)
    if folded.startswith("bizum de ") and _folded(contact or "").startswith(
        folded.removeprefix("bizum de ")
    ):
        return None
    return memo


def _folded(text: str) -> str:
    """'Ana López' -> 'ana lopez'"""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def _cents(amount: str) -> int:
    """'1.234,56' -> 123456, without passing through a float."""
    euros, cents = amount.replace(".", "").split(",")
    return int(euros) * 100 + int(cents)
