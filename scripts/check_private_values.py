"""Refuses text that holds a real value from the private samples.

This repo's fixtures are made up, as if it were public; a real amount or name copied from a
sample stays in history for good. The real values are every amount and every number of
six or more digits in any sample, and the merchant and the contact of each notice.

    check_private_values.py            the lines the staged changes add (pre-commit)
    check_private_values.py --worktree the lines the working tree adds, and new files
                                       (make fix)
    check_private_values.py FILE...    those files whole (commit-msg; a PR body)
    check_private_values.py --all      every tracked file

Without the samples (CI, another clone) it passes in silence. It names where a value
is, never the value.
"""

import re
import sys
from collections.abc import Iterable, Iterator
from datetime import datetime
from fnmatch import fnmatch
from itertools import chain
from pathlib import Path

from check_file_size import git
from private_samples import FOLDER, notices, sample_texts

from aiberfinance.capture.notice_reader import AdvanceNotice, read_notice

# "12,40", "12.40" and "1.234,56", but not the start of "0.12.40" or of "12,405".
# shortcut: an amount written in cents ("1240") passes; any number would be one. Upgrade
# if a real amount ever gets in that way.
_AMOUNT = re.compile(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+|\d+)[.,](\d{2})(?![.,]?\d)")
_LONG_NUMBER = re.compile(
    r"\d{6,}"
)  # as one run: "900 000000" passes as two short ones
_SHORTEST_NAME = 4
# Lock files are written by tools, and what they hold was never typed from a sample.
EXEMPT = ("*.lock", "*-lock.json")

type Line = tuple[str, int, str]  # file, line number, text


def numbers(text: str) -> Iterator[tuple[int, str]]:
    """Where each amount and long number of a text starts, and the number in one
    written form: an amount in cents, so "1.530,44" and "1530.44" are the same."""
    for amount in _AMOUNT.finditer(text):
        cents = int(amount[1].replace(".", "")) * 100 + int(amount[2])
        if cents:  # zero is nobody's amount
            yield amount.start(), f"{cents} cents"
    for number in _LONG_NUMBER.finditer(text):
        if number[0].strip("0"):  # all zeros is how this repo writes a made-up number
            yield number.start(), number[0]


def real_values() -> tuple[set[str], set[str]]:
    """The samples' numbers, and their notices' merchants and contacts casefolded."""
    real_numbers = {number for _, text in sample_texts() for _, number in numbers(text)}
    names = set()
    for notice in notices():
        # Any day reads a notice's names; the day read is not used.
        read = read_notice(notice, datetime(2026, 1, 1))
        if isinstance(read, AdvanceNotice):
            found: tuple[str | None, ...] = (read.issuer,)
        else:
            found = (read.merchant, read.contact) if read else ()
        for name in found:
            if name and len(name) >= _SHORTEST_NAME:
                names.add(name.casefold())
    return real_numbers, names


def added_lines(*compared: str) -> Iterator[Line]:
    """Each line `git diff <compared>` adds: "--cached" for the staged changes."""
    diff = git("diff", *compared, "--unified=0", "--no-color", "--no-ext-diff")
    path, number = "", 0
    for line in diff.decode("utf-8", errors="replace").splitlines():
        if line.startswith("+++ "):
            path = line.removeprefix("+++ ").removeprefix("b/")
        elif hunk := re.match(r"@@ -\S+ \+(\d+)", line):
            number = int(hunk[1])
        elif line.startswith("+"):
            yield path, number, line[1:]
            number += 1


def file_lines(paths: list[str]) -> Iterator[Line]:
    for path in paths:
        if Path(path).is_dir():  # a link to a folder, whose files are listed apart
            continue
        text = Path(path).read_text("utf-8", errors="replace")
        for number, line in enumerate(text.splitlines(), start=1):
            yield path, number, line


def tracked_paths() -> list[str]:
    return [path for path in git("ls-files", "-z").decode().split("\0") if path]


def new_paths() -> list[str]:
    """The files git does not track nor ignore."""
    output = git("ls-files", "--others", "--exclude-standard", "-z")
    return [path for path in output.decode().split("\0") if path]


def refused(lines: Iterable[Line]) -> bool:
    """Whether any line holds a real value, saying on stderr where each one is."""
    if not FOLDER.is_dir():
        return False
    real_numbers, names = real_values()
    found = False
    for path, number, line in lines:
        folded = line.casefold()
        columns = [at for at, value in numbers(line) if value in real_numbers]
        columns += [folded.index(name) for name in names if name in folded]
        for column in sorted(columns):
            found = True
            print(
                f"{path}:{number}:{column + 1}: the value here appears in a real "
                "sample: invent another.",
                file=sys.stderr,
            )
    return found


def main(arguments: list[str]) -> int:
    lines: Iterable[Line]
    if arguments == ["--all"]:
        lines = file_lines(tracked_paths())
    elif arguments == ["--worktree"]:
        lines = chain(added_lines("HEAD"), file_lines(new_paths()))
    elif arguments:
        lines = file_lines(arguments)
    else:
        lines = added_lines("--cached")
    written_by_hand = (
        line
        for line in lines
        if not any(fnmatch(line[0], pattern) for pattern in EXEMPT)
    )
    return 1 if refused(written_by_hand) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
