"""Which months a year's figures count, once some come from the old spreadsheet (glossary:
Total de Sheets): those lack CaixaBank, so they never add up with the system's."""


def counted_months(
    year: int, complete: list[str], sheets_by_month: dict[str, bool]
) -> tuple[list[str], bool]:
    """Of the year's complete months, the system's; or the spreadsheet's, in a year with
    movements in no other month. A month with no movements counts, as nothing in and out.
    And whether it is such a year. sheets_by_month: every month with movements, and
    whether it holds a Sheets total."""
    sheets = [s for month, s in sheets_by_month.items() if month[:4] == f"{year:04}"]
    only_sheets = bool(sheets) and all(sheets)
    return [
        m for m in complete if sheets_by_month.get(m, only_sheets) == only_sheets
    ], only_sheets
