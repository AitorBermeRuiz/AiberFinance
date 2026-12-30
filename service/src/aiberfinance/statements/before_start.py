"""What a file brings from before the start date of its account, or of its credit card:
some banks do not let the owner choose the dates of a download. It is left out unless the
owner asks for it."""

from aiberfinance.statements.schemas import BeforeStart
from aiberfinance.statements.statement_reader import ReadLine, ReadStatement

_MONTHS = [
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]


def split_at_start(
    read: ReadStatement, start_date: str
) -> tuple[list[ReadLine], dict[str, int] | None, BeforeStart | None]:
    """The lines the bank booked from the start date on, the file's figures as if it had
    started there, and what is left out, if anything. By the day the bank booked each and
    not its real day: the opening balance does not hold a purchase booked later, and
    without its line the balances would not chain."""
    kept = [line for line in read.lines if line.booking_date >= start_date]
    left_out = [line for line in read.lines if line.booking_date < start_date]
    if not left_out:
        return kept, read.figures, None
    figures = read.figures
    if figures and "total" in figures:  # which the lines kept must sum
        cents = sum(line.amount_cents for line in left_out)
        figures = figures | {"total": figures["total"] - cents}
    return kept, figures, BeforeStart(lines=len(left_out), start_date=start_date)


def left_out_sentence(before: BeforeStart | None) -> str:
    """What the upload's summary adds of the lines left out."""
    if before is None:
        return ""
    day = _in_words(before.start_date)
    if before.lines == 1:
        return f" 1 línea anterior al {day}, descartada."
    return f" {before.lines} líneas anteriores al {day}, descartadas."


def nothing_since_start(before: BeforeStart, name: str) -> str:
    """Why a file with nothing from the start date of the account or card on is refused."""
    lines = (
        "La única línea del fichero es anterior"
        if before.lines == 1
        else f"Las {before.lines} líneas del fichero son anteriores"
    )
    return (
        f"{lines} al {_in_words(before.start_date)}, el día de arranque de {name}: "
        "no se ha subido nada."
    )


def _in_words(day: str) -> str:
    """'2026-11-01' as '1 de noviembre de 2026'."""
    year, month, date = day.split("-")
    return f"{int(date)} de {_MONTHS[int(month) - 1]} de {year}"
