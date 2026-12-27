"""What CaixaBank writes in an account statement line: its two texts, "Movimiento" and
"Más datos" (a line's text holds the first, a line break and the second), told by their
shape: a payroll, a receipt, a transfer to a recipient the owner named, or the rest
(spec: Statements, bank-specific knowledge). The sample has no Bizum, cash machine nor
received transfer, so those fall to the rest until a file shows their shape."""

import re
from datetime import date
from typing import Any

from aiberfinance.shared.trimming import trimmed
from aiberfinance.statements.banks.openbank_lines import LineShape
from aiberfinance.statements.banks.openbank_lines import names_it as merchant_names_it

# "NOMINA TRF" and, in the second text, "<payer code>-<payer>".
_PAYROLL = re.compile(r"(?:\d+-)?(?P<payer>.+)")
# A receipt or a loan instalment ("PRES.<number>"); a receipt may write its day, as
# "CUOTA AGRUPADA <creditor> 01-11-2026".
_CHARGE = re.compile(r"RECIBO\b.*|PRES\.\d*", re.IGNORECASE)
# A payroll, a receipt or a loan instalment in a stored text, where a space joins the two;
# and a Bizum, told by its name alone while no file shows its shape.
_NO_TRANSFER = re.compile(
    r"(?:NOMINA TRF|RECIBO|PRES\.\d*)(?: .*)?|.+ recibo de .*|.*\bBIZUM\b.*",
    re.IGNORECASE,
)
_WRITTEN_DAY = re.compile(r"(?P<d>\d{2})-(?P<m>\d{2})-(?P<y>\d{4})\b")


def read_line(text: str) -> LineShape | None:
    """text: the line as the bank wrote it, its two texts apart by a line break; None
    for a shape not known here."""
    first, _, second = text.partition("\n")
    first, second = " ".join(first.split()), " ".join(second.split())
    if first.upper() == "NOMINA TRF" and (payer := _PAYROLL.fullmatch(second)):
        return LineShape(contact=trimmed(payer["payer"]), memo=first)
    if _CHARGE.fullmatch(first) or second.lower().startswith("recibo de "):
        return LineShape(merchant=trimmed(first), day=_written_day(second))
    if second:  # what the owner wrote and, as second text, who it went to
        return LineShape(contact=trimmed(second), memo=trimmed(first))
    return None


def says_no_transfer(text: str) -> bool:
    """Whether a line's stored text says it is something else than a transfer."""
    return _NO_TRANSFER.fullmatch(text) is not None


def names_it(movement: dict[str, Any], line: dict[str, Any]) -> bool:
    """Whether a line names the movement: as Openbank's does by merchant, or by the
    memo the owner wrote, which an alert email of a transfer carries too."""
    memo = (movement["memo"] or "").casefold()
    return merchant_names_it(movement, line) or (
        bool(memo) and memo == (line["memo"] or "").casefold()
    )


def _written_day(text: str) -> date | None:
    if found := _WRITTEN_DAY.search(text):
        try:
            return date(int(found["y"]), int(found["m"]), int(found["d"]))
        except ValueError:  # a day that does not exist: as if it were not written
            return None
    return None
