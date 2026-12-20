"""Statement reading (ADR 0005): a file is read with a statement template, which says
which column holds each datum and how dates and amounts are written. What comes after
works on read lines and does not depend on the bank. Only tables are read: HTML tables
binary Excel sheets (.xls) and CSV.
"""

import csv
import io
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from html.parser import HTMLParser
from typing import Any

import xlrd  # type: ignore[import-untyped]

from aiberfinance.shared.bounds import MAX_CENTS
from aiberfinance.shared.trimming import trim


@dataclass(frozen=True)
class ReadLine:
    booking_date: str
    value_date: str | None
    time: str | None  # 'HH:MM', a credit card's lines only
    text: str  # trimmed (ADR 0009)
    amount_cents: int
    balance_cents: int | None
    repeat_no: int  # 1, 2, 3... among identical lines of the file
    # As the bank wrote it, for what only its untrimmed text tells: never stored.
    raw_text: str = field(repr=False)


@dataclass(frozen=True)
class ReadStatement:
    covers_until: str | None  # the day the file says it was downloaded, if it says
    lines: list[ReadLine]  # oldest first
    # A credit card file's total, limit and available, in cents; None for any other.
    figures: dict[str, int] | None = None


class UnreadableLine(Exception):
    """The file is of the template, but one of its lines cannot be read."""


def read_statement(content: bytes, template: dict[str, Any]) -> ReadStatement | None:
    """The file read with the template; None when it is not of that template. Raises
    UnreadableLine, with a Spanish sentence, for a line that cannot be read: a file is
    taken whole or not at all."""
    table = _TABLES[template["table"]](content, template)
    if table is None:
        return None
    columns: dict[str, str] = template["columns"]
    header = next(
        (
            n
            for n, row in enumerate(table.rows)
            if set(columns.values()) <= {cell.strip() for cell in row}
        ),
        None,
    )
    if header is None:
        return None
    names = [cell.strip() for cell in table.rows[header]]
    where = {datum: names.index(name) for datum, name in columns.items()}
    labels = template.get("figures", {})
    figures = _figures(table.rows, labels, template)
    lines = []
    for n, row in enumerate(table.rows[header + 1 :], start=1):
        if _first_cell(row) in labels.values():  # the closing Total row is no line
            continue
        cells = {d: row[i].strip() if i < len(row) else "" for d, i in where.items()}
        if not any(cells.values()):  # the bank's closing border row
            continue
        if more := cells.pop("more_text", ""):  # a second text, kept on its own line
            cells["text"] += f"\n{more}"
        try:
            lines.append((_line(cells, template), cells["text"]))
        except ValueError:
            raise UnreadableLine(
                f"No se ha podido leer la línea {n} del fichero."
            ) from None
    if template["newest_first"]:
        lines.reverse()
    return ReadStatement(
        covers_until=_covers_until(table.text, template),
        lines=_numbered(lines),
        figures=figures,
    )


def _first_cell(row: list[str]) -> str:
    return next((cell.strip() for cell in row if cell.strip()), "")


def _figures(
    rows: list[list[str]], labels: dict[str, str], template: dict[str, Any]
) -> dict[str, int] | None:
    """What a file writes beside each label ("Límite:", "Total"), as cents: the cell
    after the label's, 'EUR' dropped. None when the template has no figures."""
    if not labels:
        return None
    found = {}
    for figure, label in labels.items():
        for row in rows:
            cells = [cell.strip() for cell in row if cell.strip()]
            if cells[:1] == [label] and len(cells) > 1:
                try:
                    found[figure] = _cents(
                        cells[1].removesuffix("EUR").strip(), template
                    )
                except ValueError:
                    raise UnreadableLine(
                        f"No se ha podido leer «{label}» del fichero."
                    ) from None
                break
        else:
            raise UnreadableLine(f"Falta «{label}» en el fichero.")
    return found


def _covers_until(text: str, template: dict[str, Any]) -> str | None:
    # A file may not say when it was downloaded: the upload's day then stands for it.
    pattern = template.get("covers_until")
    found = re.search(pattern, text) if pattern else None
    try:
        # The download day may be written otherwise than the lines' days.
        written = template | {
            "date_format": template.get("covers_until_format", template["date_format"])
        }
        return _day(found.group(1), written) if found else None
    except ValueError:  # a day that does not exist: as if it were not written
        return None


def _line(cells: dict[str, str], template: dict[str, Any]) -> dict[str, Any]:
    value_date = cells.get("value_date")
    balance = cells.get("balance")
    return {
        "booking_date": _day(cells["booking_date"], template),
        "value_date": _day(value_date, template) if value_date else None,
        "time": _time(cells["time"]) if cells.get("time") else None,
        "text": trim(cells["text"]),
        "amount_cents": _cents(cells["amount"], template),
        "balance_cents": _cents(balance, template) if balance else None,
    }


def _time(written: str) -> str:
    return datetime.strptime(written, "%H:%M").strftime("%H:%M")


def _numbered(lines: list[tuple[dict[str, Any], str]]) -> list[ReadLine]:
    """Each line with its repetition number among the identical ones before it, as
    they are stored."""
    seen: Counter[tuple[Any, ...]] = Counter()
    numbered = []
    for line, raw_text in lines:
        key = tuple(line.values())
        seen[key] += 1
        numbered.append(ReadLine(**line, repeat_no=seen[key], raw_text=raw_text))
    return numbered


def _day(written: str, template: dict[str, Any]) -> str:
    return datetime.strptime(written, template["date_format"]).date().isoformat()


def _cents(written: str, template: dict[str, Any]) -> int:
    """'-1.087,30' as -108730, with the template's decimal mark; ValueError otherwise."""
    decimal = template["decimal_mark"]
    thousands = "." if decimal == "," else ","
    pattern = rf"-?\d{{1,3}}(\{thousands}?\d{{3}})*\{decimal}\d{{2}}"
    if not re.fullmatch(pattern, written):
        raise ValueError(f"not an amount: {written!r}")
    cents = int(re.sub(r"\D", "", written)) * (-1 if written.startswith("-") else 1)
    if abs(cents) > MAX_CENTS:
        raise ValueError(f"too large: {written!r}")
    return cents


_EXCEL = bytes.fromhex("d0cf11e0a1b11ae1")  # how a binary Excel file starts


@dataclass(frozen=True)
class _Table:
    rows: list[list[str]]
    text: str  # the whole file's text, for what is written outside the table


def _html_table(content: bytes, template: dict[str, Any]) -> _Table:
    parser = _HtmlTable()
    parser.feed(content.decode(template["encoding"], errors="replace"))
    parser.close()
    return _Table(parser.rows, parser.text)


def _xls_table(content: bytes, template: dict[str, Any]) -> _Table | None:
    """The first sheet of a binary Excel as the text a bank's table would hold: a date
    cell as the template writes a date, a number as an amount with its decimal mark.
    None when the content is no Excel."""
    if not content.startswith(_EXCEL):
        return None
    try:
        book = xlrd.open_workbook(file_contents=content)
    except Exception:  # the library raises whatever a damaged file makes it trip on
        return None
    rows = [
        [_xls_text(cell, book.datemode, template) for cell in row]
        for row in book.sheet_by_index(0).get_rows()
    ]
    return _Table(rows, "")


def _xls_text(cell: Any, datemode: int, template: dict[str, Any]) -> str:
    if cell.ctype == xlrd.XL_CELL_DATE:
        day = xlrd.xldate_as_datetime(cell.value, datemode)
        return str(day.strftime(template["date_format"]))
    if cell.ctype == xlrd.XL_CELL_NUMBER:
        return f"{cell.value:.2f}".replace(".", template["decimal_mark"])
    return str(cell.value)


def _csv_table(content: bytes, template: dict[str, Any]) -> _Table | None:
    if b"\0" in content:  # a binary file is no text
        return None
    text = content.decode(template["encoding"], errors="replace")
    reader = csv.reader(io.StringIO(text), delimiter=template["delimiter"])
    return _Table(list(reader), "")


_TABLES = {"html": _html_table, "xls": _xls_table, "csv": _csv_table}


@dataclass(frozen=True)
class Sample:
    """What a file no template reads looks like: how a template would open it, and its
    first rows as text."""

    table: str  # 'html', 'xls' or 'csv'
    encoding: str | None
    delimiter: str | None
    rows: list[list[str]]


def sample(content: bytes, rows: int = 12) -> Sample | None:
    """How the file opens as a table and its first rows; None when it is none: no
    two rows of two columns. A date cell is written yyyy-mm-dd and a number with a
    point."""
    if content.startswith(_EXCEL):
        found = _xls_table(content, {"date_format": "%Y-%m-%d", "decimal_mark": "."})
        opened = Sample("xls", None, None, found.rows if found else [])
    elif re.search(rb"<table", content, re.IGNORECASE):
        encoding = _text_encoding(content)
        opened = Sample(
            "html", encoding, None, _html_table(content, {"encoding": encoding}).rows
        )
    elif b"\0" not in content:
        encoding = _text_encoding(content)
        head = content.decode(encoding, errors="replace").splitlines()[:10]
        delimiter = max(";,\t", key=lambda mark: sum(line.count(mark) for line in head))
        found = _csv_table(content, {"encoding": encoding, "delimiter": delimiter})
        opened = Sample("csv", encoding, delimiter, found.rows if found else [])
    else:
        return None
    opened.rows[:] = [[cell.strip() for cell in row] for row in opened.rows[:rows]]
    nonempty = [row for row in opened.rows if sum(bool(cell) for cell in row) >= 2]
    return opened if len(nonempty) >= 2 else None


def _text_encoding(content: bytes) -> str:
    """utf-8 when the text is, else iso-8859-1, which any bytes are."""
    try:
        content.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        return "iso-8859-1"


class _HtmlTable(HTMLParser):
    """Every row of every table as its cells' text, and the whole text of the page.
    Lenient, as banks write it: a self-closed cell is an empty one, and tags between
    a row and its cells are ignored."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self._cell: list[str] | None = None
        self._text: list[str] = []

    @property
    def text(self) -> str:
        return " ".join(self._text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th"):
            self._end_cell()
            self._cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th", "tr"):
            self._end_cell()

    def handle_data(self, data: str) -> None:
        self._text.append(data)
        if self._cell is not None:
            self._cell.append(data)

    def _end_cell(self) -> None:
        if self._cell is not None:
            if not self.rows:
                self.rows.append([])
            self.rows[-1].append("".join(self._cell))
            self._cell = None
