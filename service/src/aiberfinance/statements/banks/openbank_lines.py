"""What Openbank writes in an account statement line's text: the real day of a card or
Bizum purchase, the merchant, who a Bizum or a transfer went to or came from and what
for, and a direct debit's creditor (spec: Statements, bank-specific knowledge)."""

import re
from datetime import date
from typing import Any, Literal, NamedTuple

from aiberfinance.shared.trimming import trimmed


class LineShape(NamedTuple):
    """What a line says, trimmed (ADR 0009); None for what it does not say."""

    merchant: str | None = None
    contact: str | None = None
    memo: str | None = None
    day: date | None = None  # the real day, when the text carries it
    card_last4: str | None = None  # the card that paid, to tell which one it was
    # A line that is no movement (ADR 0004): of the credit card's settlement or of the
    # virtual card's top-up, which also is the money taken back from it.
    kind: Literal["settlement", "topup"] | None = None
    bizum_sent: bool = False  # a Bizum the owner sent: its memo is the owner's words
    cash: bool = False  # a cash machine withdrawal or deposit


# Received, normal or immediate, and made, immediate.
_TRANSFER = re.compile(
    r"TRANSFERENCIA (?:INMEDIATA )?(?:A FAVOR )?DE (?P<contact>.+?),? "
    r"CONCEPTO (?P<memo>.*)"
)
_DAY = r"(?P<day>\d{4}-\d{2}-\d{2})"
# Each shape on the raw text, before trimming: a card's number is read for its last
# four digits, and a mandate reference marks where the creditor ends. A stored text,
# trimmed, reads the same bar the card's number, which trimming took.
_SHAPES = [
    # "Apple pay: COMPRA EN <merchant>, CON LA TARJETA : <card> EL <day>"
    re.compile(
        r"(?:.*?: )?COMPRA EN (?P<merchant>.+?), CON LA TARJETA : ?(?:\d*(?P<card>\d{4}))? "
        rf"EL {_DAY}"
    ),
    # "COMPRA BIZUM <merchant> <day> PEDIDO <order>"
    re.compile(rf"COMPRA BIZUM (?P<merchant>.+?) {_DAY} PEDIDO\b.*"),
    # Sent: "BIZUM A FAVOR DE <name> <initials> CONCEPTO: <memo>"; received the same
    # without "A FAVOR" nor the colon, and "Sin concepto" when the memo was empty.
    re.compile(r"BIZUM (?:A FAVOR )?DE (?P<contact>.+?) CONCEPTO:? ?(?P<memo>.*)"),
    _TRANSFER,
    # "RECIBO <creditor> Nº RECIBO <number> REF. MANDATO <reference>"
    re.compile(r"RECIBO (?P<merchant>.+?) N[º°] RECIBO\b.*"),
]
_NO_MEMO = "Sin concepto"
# The lines that bring no movement. The settlement is seen in a real file ("RECOBRO DE
# LIQUIDACION ..."), and so is the money taken back from the virtual card ("DESCARGA TARJETA
# PREPAGO"), a top-up with the opposite sign. No real top-up has been seen, so its wording is
# a guess: replace it with the bank's when a file shows it. Any other is marked by hand.
# Cash machine lines. The withdrawal's wording is from an earlier sample; the deposit's is
# a guess, to replace with the bank's when a file shows it.
_CASH = re.compile(r"(?:DISPOSICION|INGRESO) EN (?:CAJERO|EFECTIVO)\b.*")
_NO_MOVEMENT: list[tuple[re.Pattern[str], Literal["settlement", "topup"]]] = [
    (
        re.compile(r"(?:RECOBRO DE )?LIQUIDACION DE LA TARJETA DE CREDITO\b.*"),
        "settlement",
    ),
    (
        re.compile(r"(?:CARGA|RECARGA|TRASPASO A) (?:DE )?(?:LA )?TARJETA VIRTUAL\b.*"),
        "topup",
    ),
    (re.compile(r"DESCARGA TARJETA PREPAGO\b.*"), "topup"),
]


def read_line(text: str) -> LineShape | None:
    """text: the line's text as the bank wrote it, before trimming, or as stored; None
    for a shape not known here."""
    text = " ".join(text.split())
    for wording, kind in _NO_MOVEMENT:
        if wording.fullmatch(text):
            return LineShape(kind=kind)
    if _CASH.fullmatch(text):
        return LineShape(cash=True)
    for shape in _SHAPES:
        if read := shape.fullmatch(text):
            found = read.groupdict()
            memo = found.get("memo")
            return LineShape(
                merchant=trimmed(found.get("merchant")),
                contact=trimmed(found.get("contact")),
                memo=None
                if memo == _NO_MEMO
                else trimmed(_without_tail(memo) if shape is _TRANSFER else memo),
                day=_day(found.get("day")),
                card_last4=found.get("card"),
                bizum_sent=text.startswith("BIZUM A FAVOR DE "),
            )
    return None


def says_no_transfer(text: str) -> bool:
    """Whether a line's stored text says it is something else than a transfer: a
    purchase, a Bizum, a receipt or cash. A shape not known here may be one."""
    return read_line(text) is not None and not _TRANSFER.fullmatch(text)


def read_card_line(text: str) -> LineShape | None:
    """A credit card file's line: the merchant, cut short by the bank, after the wallet
    that paid ("Apple pay: ") when there is one."""
    merchant = trimmed(" ".join(text.split()).split(": ", 1)[-1])
    return LineShape(merchant=merchant) if merchant else None


def _without_tail(memo: str | None) -> str | None:
    """A received transfer's memo ends with its first three or four letters again
    ("Pago IBI Pag"): that tail goes."""
    words = (memo or "").split()
    tail = words[-1].lower() if len(words) > 1 else ""
    if len(tail) in (3, 4) and words[0].lower().startswith(tail):
        return " ".join(words[:-1])
    return memo


def _day(written: str | None) -> date | None:
    try:
        return date.fromisoformat(written) if written else None
    except ValueError:  # a day that does not exist: as if it were not written
        return None


def names_it(movement: dict[str, Any], line: dict[str, Any]) -> bool:
    """Whether a line (its merchant and contact, as read_line gives them) names the
    movement: one merchant starts the other, or the contact is the movement's in the
    statement's form, its first name and the initials of the next two words ("Ana
    López García" is "ANA L G")."""
    merchant = (movement["merchant"] or "").casefold()
    named = (line["merchant"] or "").casefold()
    if (
        merchant
        and named
        and (merchant.startswith(named) or named.startswith(merchant))
    ):
        return True
    contact = line["contact"]
    return bool(contact and movement["contact"]) and (
        statement_form(movement["contact"]) == contact.upper()
    )


def statement_form(contact: str) -> str:
    """'Ana López G.' as Openbank writes it in a Bizum line: 'ANA L G'."""
    first, *rest = contact.upper().split()
    return " ".join([first, *(word[0] for word in rest[:2])])
