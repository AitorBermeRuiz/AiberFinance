"""Reads the raw text of a bank notice, moved from the previous bot. Patterns, no AI.

Today it reads one Openbank date form ("el DD/MM HH:MM") and two kinds of notice;
every other text reads to nothing.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

MADRID = ZoneInfo("Europe/Madrid")
_AMOUNT = r"(\d{1,3}(?:\.\d{3})*,\d{2}|\d+,\d{2})"
_CARD_PURCHASE = re.compile(
    r"^Openbank info: pago con tu tarjeta \*\*(\d{4}) el (\d{2})/(\d{2}) (\d{2}:\d{2}) "
    rf"por {_AMOUNT} EUR en (.+)$"
)
_BIZUM_RECEIVED = re.compile(
    rf"^Has recibido un Bizum de {_AMOUNT} EUR de (.+?) por (.+)$"
)


@dataclass(frozen=True)
class CardPurchase:
    date: date
    time: str  # HH:MM
    amount_cents: int  # positive: what the notice says was paid
    merchant: str
    card_last4: str


@dataclass(frozen=True)
class BizumReceived:
    date: date
    time: str  # HH:MM
    amount_cents: int
    contact: str
    memo: str


def read_notice(
    raw_text: str, received_at: datetime
) -> CardPurchase | BizumReceived | None:
    """Read a card purchase or a received Bizum; None for any other text."""
    text = " ".join(raw_text.split()).removesuffix(".")
    received = (
        received_at.replace(tzinfo=MADRID)
        if received_at.tzinfo is None
        else received_at.astimezone(MADRID)
    )

    if m := _CARD_PURCHASE.match(text):
        last4, day, month, hour, amount, merchant = m.groups()
        # The notice has no year: a day later than the day after its arrival is from
        # last year. One day of slack, as the two clocks can disagree around midnight.
        tomorrow = received.date() + timedelta(days=1)
        year = tomorrow.year - ((int(month), int(day)) > (tomorrow.month, tomorrow.day))
        try:
            day_of_purchase = date(year, int(month), int(day))
            time.fromisoformat(hour)
        except ValueError:
            return None  # a day or time that does not exist is not a notice we can read
        if not (cents := _cents(amount)):
            return None  # nothing paid is not a movement
        return CardPurchase(day_of_purchase, hour, cents, merchant, last4)

    if m := _BIZUM_RECEIVED.match(text):
        amount, contact, memo = m.groups()
        # No date in the text: it happened when it arrived.
        return BizumReceived(
            received.date(), received.strftime("%H:%M"), _cents(amount), contact, memo
        )

    return None


def _cents(amount: str) -> int:
    """'1.234,56' -> 123456, without passing through a float."""
    euros, cents = amount.replace(".", "").split(",")
    return int(euros) * 100 + int(cents)
