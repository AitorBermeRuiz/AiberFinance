"""A made-up Openbank credit card statement in the shape the bank exports it, abridged: an
HTML table with an .xls extension in ISO-8859-1, a header of figures, one row per line
(date written with dashes, time, a merchant cut short) and a closing Total row. The card
number is a long number that no amount or date here holds, so the privacy test can look
for it."""

OPENBANK_CARD_NUMBER = "4000 1234 5678 0001"
_ROW = "<tr><td />{cells}</tr>"


def _cells(*values: str) -> str:
    return "".join(f"<td>{value}</td><td />" for value in values)


def openbank_card_file(
    *lines: tuple[str, str, str, str],
    total: str,
    limit: str = "500,00",
    available: str,
    downloaded: str = "05/11/2026 09:30h",
) -> bytes:
    """lines, newest first: (day 'DD-MM-YYYY', time 'HH:MM', merchant as the bank cut it,
    amount '-12,40'); the figures as the header and the Total row write them."""
    head = [
        ("Tarjetas - Movimientos",),
        (f"Fecha descarga: <b>{downloaded}</b>",),
        ("N&ordm; de Tarjeta:", OPENBANK_CARD_NUMBER),
        ("Tipo de tarjeta:", "V.OPEN CREDIT ALTA"),
        ("Titular:", "LÓPEZ GARCÍA ANA"),
        ("L&iacute;mite:", f"{limit} EUR"),
        ("Dispuesto:", "0,00 EUR"),
        ("Disponible:", f"{available} EUR"),
        ("Fecha Operaci&oacute;n", "Hora", "Concepto", "Situaci&oacute;n", "Localidad"),
    ]
    rows = [_ROW.format(cells=_cells(*row)) for row in head[:-1]]
    columns = ("Fecha Operaci&oacute;n", "Hora", "Concepto", "Situaci&oacute;n")
    rows.append(_ROW.format(cells=_cells(*columns, "Localidad", "Importe", "Divisa")))
    for day, time, merchant, amount in lines:
        cells = _cells(day, time, merchant, "LIQUIDADO", "MADRID", amount, "EUR")
        rows.append(_ROW.format(cells=cells))
    rows.append(_ROW.format(cells=_cells("Total", total, "EUR")))
    page = f"<html><body><table>{''.join(rows)}</table></body></html>"
    return page.encode("iso-8859-1")
