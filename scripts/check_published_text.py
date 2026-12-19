"""Claude Code hook: refuses a `gh` command that would publish a real value from the
private samples.

An issue, a PR or a comment is public the moment `gh` sends it, and no commit is made
for the pre-commit hook to check. `.claude/settings.json` gives this script each Bash
call that runs `gh`, as the JSON Claude Code writes on stdin. It checks the command's
text and each file a `gh` invocation reads its text from: --body-file, --input, a
`gh api` field written key=@file. A file it cannot read is refused, not skipped: what
it holds would be published unchecked. Exit code 2 refuses the call and shows Claude what
stderr says: where a value is, never the value.
"""

import json
import os
import shlex
import sys
from collections.abc import Iterator
from itertools import chain, pairwise
from pathlib import Path

from check_private_values import Line, file_lines, refused
from private_samples import FOLDER

# The options that make gh read text from a file. -F is --body-file for an issue or a
# PR, and --field for `gh api`.
FILE_OPTIONS = ("--body-file", "--notes-file", "--input", "--field", "-F")
SHELL_OPERATORS = set("();<>|&")
CHANGES_DIRECTORY = ("cd", "pushd")


class CannotCheck(Exception):
    """The command publishes text this check cannot read."""


def command_lines(command: str) -> Iterator[Line]:
    for number, line in enumerate(command.splitlines(), start=1):
        yield "the command", number, line


def words_of(command: str) -> list[str]:
    """The command's words as the shell splits them, each operator a word of its own."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    return list(lexer)


def file_option_values(words: list[str]) -> Iterator[str]:
    """What each file option of a gh invocation is given: its next word, or what follows
    its "=". Another program's options (`grep -F`) are none of them."""
    in_gh, arguments = False, [""]
    for word in words:
        if word == "gh":
            in_gh = True
        elif set(word) <= SHELL_OPERATORS:
            in_gh = False
            arguments.append("")  # no option reaches across an operator for its value
        elif in_gh:
            arguments.append(word)
    for word, following in pairwise([*arguments, ""]):
        option, joined, value = word.partition("=")
        if word in FILE_OPTIONS:
            yield following
        elif joined and option in FILE_OPTIONS:
            yield value
        elif word.startswith("-F"):
            yield word.removeprefix("-F")  # the value attached: -Fbody.md


def published_files(command: str, folder: Path) -> list[str]:
    """The files the command's gh invocations read the text they publish from."""
    # shortcut: text a command substitution brings in ("$(cat body.md)") and -F inside a
    # cluster of short options ("-wF body.md") are not followed. Upgrade if a body ever
    # gets through that way.
    try:
        words = words_of(command)
    except ValueError:
        if any(option in command for option in FILE_OPTIONS):
            raise CannotCheck(
                "it cannot be split into words, so the file it publishes is unknown: "
                "run `gh` in a command of its own"
            ) from None
        return []
    files = []
    for value in file_option_values(words):
        _, reads_file, path = value.partition("=@")  # gh api: key=@file
        if not reads_file:
            if "=" in value:
                continue  # a gh api field whose value is in the command itself
            path = value
        if path == "-":
            raise CannotCheck(
                "it reads the text from stdin: write the text to a file and name the file"
            )
        file = Path(os.path.expandvars(path)).expanduser()
        if not file.is_absolute():
            if any(word in CHANGES_DIRECTORY for word in words):
                raise CannotCheck(
                    f"it changes directory, so `{path}` is not where this check would "
                    "look: name the file by its absolute path"
                )
            file = folder / file
        if not file.is_file():
            raise CannotCheck(
                f"`{path}` cannot be read from here: name the file by a plain path"
            )
        files.append(str(file))
    return files


def main() -> int:
    if not FOLDER.is_dir():
        return 0  # no samples to compare with: CI, or another clone
    call = json.load(sys.stdin)
    command = call["tool_input"]["command"]
    try:
        files = published_files(command, Path(call.get("cwd", ".")))
    except CannotCheck as problem:
        print(f"the command: {problem}.", file=sys.stderr)
        return 2
    return 2 if refused(chain(command_lines(command), file_lines(files))) else 0


if __name__ == "__main__":
    sys.exit(main())
