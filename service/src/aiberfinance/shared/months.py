"""A month as the owner reads it."""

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


def month_in_words(month: str) -> str:
    """'2026-11' as 'noviembre de 2026'."""
    year, number = month.split("-")
    return f"{_MONTHS[int(number) - 1]} de {year}"
