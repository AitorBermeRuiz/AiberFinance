"""A made-up CaixaBank account statement in the shape the bank exports it: a binary Excel
with one sheet, an account title and a note on its first two rows, then a header and one
row per line, newest first, with real date and number cells."""

import sys
from datetime import date
from io import BytesIO

import xlwt  # type: ignore[import-untyped]

# Long numbers no answer nor stored text may hold: the account in the title and a payer
# code in a line's second text.
CAIXABANK_ACCOUNT_NUMBER = "ES0011112222330044445555"
PAYER_CODE = "12345678901"

# One line: its day, "Movimiento", "Más datos", amount and balance after it, in euros.
Line = tuple[date, str, str, float, float]


def caixabank_account_file(*lines: Line) -> bytes:
    """lines, newest first as the bank writes them."""
    book = xlwt.Workbook()
    sheet = book.add_sheet("Movimientos")
    sheet.write(0, 0, f"Movimientos de la cuenta {CAIXABANK_ACCOUNT_NUMBER}")
    sheet.write(1, 0, "Importes expresados en euros")
    for column, name in enumerate(
        ("Fecha", "Fecha valor", "Movimiento", "Más datos", "Importe", "Saldo")
    ):
        sheet.write(2, column, name)
    day_style = xlwt.easyxf(num_format_str="DD/MM/YYYY")
    for row, (day, concept, more, amount, balance) in enumerate(lines, start=3):
        sheet.write(row, 0, day, day_style)
        sheet.write(row, 1, day, day_style)
        sheet.write(row, 2, concept)
        sheet.write(row, 3, more)
        sheet.write(row, 4, amount)
        sheet.write(row, 5, balance)
    out = BytesIO()
    book.save(out)
    return out.getvalue()


if __name__ == "__main__":
    # For the end-to-end suite, which cannot write an Excel: one line, as
    # "python caixabank_files.py YYYY-MM-DD CONCEPT MORE AMOUNT BALANCE" on stdout.
    day, concept, more, amount, balance = sys.argv[1:]
    sys.stdout.buffer.write(
        caixabank_account_file(
            (date.fromisoformat(day), concept, more, float(amount), float(balance))
        )
    )
