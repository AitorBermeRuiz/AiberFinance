"""Reads the private samples: the owner's real bank notices, alert emails and statements.

They live under the git-ignored .scratch/ of this machine only. Whoever reads them
through here may count and compare, and must never print or store what they say.
"""

import email
import email.policy
import html
import re
import subprocess
from collections.abc import Iterator
from pathlib import Path


def _folder() -> Path:
    """.scratch/ at the top of the main checkout: it is git-ignored, so a worktree has
    none of its own. Outside a repo, the one of the working directory."""
    git = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    top = Path(git.stdout.strip()).parent if git.returncode == 0 else Path.cwd()
    return top / ".scratch"


FOLDER = _folder()

_TAG = re.compile(r"<[^>]+>")
# The time a chat export writes before each notice: "03/11/26, 13:46: ".
_CHAT_PREFIX = re.compile(r"^\d{1,2}/\d{1,2}/\d{2,4},? \d{1,2}:\d{2}: ")
_EXCEL = bytes.fromhex("d0cf11e0a1b11ae1")  # how a binary Excel file starts


def sample_texts(folder: Path = FOLDER) -> Iterator[tuple[Path, str]]:
    """Every text of every sample file under the folder, with the file it is from: a
    line of a text file or an email, a cell of a statement. Nothing without the folder."""
    for path in sorted(folder.rglob("*")):
        read = _READERS.get(path.suffix.lower())
        if read is None or not path.is_file():
            continue
        for text in read(path):
            if text := " ".join(text.split()):
                yield path, text


def notices(folder: Path = FOLDER) -> list[str]:
    """Each different bank notice in the samples' text files, without the chat's time."""
    lines = (
        _CHAT_PREFIX.sub("", text)
        for path, text in sample_texts(folder)
        if path.suffix.lower() == ".txt"
    )
    return list(dict.fromkeys(line for line in lines if line))


def emails(folder: Path = FOLDER) -> list[str]:
    """The HTML body of each alert email in the samples; none for one without it."""
    bodies = []
    for path in sorted(folder.rglob("*.eml")):
        message = email.message_from_bytes(
            path.read_bytes(), policy=email.policy.default
        )
        if body := message.get_body(("html",)):
            bodies.append(body.get_content())
    return bodies


def _text_lines(path: Path) -> list[str]:
    return path.read_text("utf-8", errors="replace").splitlines()


def _email_lines(path: Path) -> list[str]:
    message = email.message_from_bytes(path.read_bytes(), policy=email.policy.default)
    lines: list[str] = []
    for part in message.walk():
        if part.get_content_type() in ("text/plain", "text/html"):
            lines += html.unescape(_TAG.sub("\n", part.get_content())).splitlines()
    return lines


def _statement_cells(path: Path) -> list[str]:
    content = path.read_bytes()
    if not content.startswith(_EXCEL):  # Openbank: an HTML table named .xls
        table = content.decode("iso-8859-1")
        cells = re.findall(r"<td[^>]*>(.*?)</td>", table, re.DOTALL | re.IGNORECASE)
        return [html.unescape(_TAG.sub(" ", cell)) for cell in cells]
    import xlrd  # type: ignore[import-untyped]  # only a binary statement needs it

    cells = []
    for sheet in xlrd.open_workbook(path).sheets():
        for cell in sheet.get_rows():
            cells += [
                # A number is an amount: written as one, "8.0" becomes "8.00".
                f"{c.value:.2f}" if c.ctype == xlrd.XL_CELL_NUMBER else str(c.value)
                for c in cell
                if c.ctype != xlrd.XL_CELL_DATE
            ]
    return cells


_READERS = {".txt": _text_lines, ".eml": _email_lines, ".xls": _statement_cells}
