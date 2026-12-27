"""Claude Code hook: refuses a `gh` command that would publish a real value from the
private samples.

An issue, a PR or a comment is on GitHub the moment `gh` sends it, and no commit is made
for the pre-commit hook to check. `.claude/settings.json` gives this script each Bash
call that runs `gh`, as the JSON Claude Code writes on stdin. It checks the command's
text and each file a `gh` invocation reads its text from: --body-file, --input, a
`gh api` field written key=@file. A file it cannot read is refused, not skipped: what
it holds would be published unchecked. Exit code 2 refuses the call and shows Claude what
stderr says: where a value is, never the value.
"""

import json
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
# A private-use character for each operator, to stand in for it where it is quoted.
STAND_INS = {ord(operator): 0xE000 + at for at, operator in enumerate("();<>|&")}
OPERATORS_BACK = {stand_in: operator for operator, stand_in in STAND_INS.items()}
CHANGES_DIRECTORY = ("cd", "pushd")


class CannotCheck(Exception):
    """The command publishes text this check cannot read."""


def command_lines(command: str) -> Iterator[Line]:
    for number, line in enumerate(command.splitlines(), start=1):
        yield "the command", number, line


def mask_quoted_operators(command: str) -> str:
    """The command with each operator character that is quoted or escaped swapped for
    its stand-in, so that splitting tells a title written "|" from a pipe."""
    masked, quote, escaped = [], "", False
    for character in command:
        literal = bool(quote) or escaped
        if escaped:
            escaped = False
        elif character == "\\" and quote != "'":
            escaped = True
        elif quote:
            quote = "" if character == quote else quote
        elif character in "'\"":
            quote = character
        masked.append(character.translate(STAND_INS) if literal else character)
    return "".join(masked)


def words_of(command: str) -> list[str | None]:
    """The command's words as the shell splits them, and None where an operator stands."""
    lexer = shlex.shlex(
        mask_quoted_operators(command), posix=True, punctuation_chars=True
    )
    lexer.whitespace_split = True
    lexer.commenters = ""
    return [
        None if set(word) <= SHELL_OPERATORS else word.translate(OPERATORS_BACK)
        for word in lexer
    ]


def gh_invocations(words: list[str | None]) -> Iterator[list[str]]:
    """The arguments of each gh invocation, up to the next shell operator: another
    program's options (`grep -F`) belong to none."""
    arguments: list[str] | None = None
    for word in [*words, None]:
        if word is None or word == "gh":
            if arguments is not None:
                yield arguments
            arguments = [] if word == "gh" else None
        elif arguments is not None:
            arguments.append(word)


def named_files(arguments: list[str]) -> Iterator[str]:
    """The files one gh invocation reads its text from, as the command names them."""
    # For gh api, -F is --field; for an issue or a PR it is --body-file.
    takes_fields = arguments[:1] == ["api"]
    for word, following in pairwise([*arguments, ""]):
        option, joined, value = word.partition("=")
        if word in FILE_OPTIONS:
            value = following
        elif word.startswith("-F"):
            option, value = "-F", word.removeprefix("-F")  # attached: -Fbody.md
        elif not (joined and option in FILE_OPTIONS):
            continue
        if option == "--field" or (option == "-F" and takes_fields):
            _, reads_file, value = value.partition("=@")  # key=@file
            if not reads_file:
                continue  # a field whose value is in the command itself
        yield value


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
    names = chain.from_iterable(map(named_files, gh_invocations(words)))
    for path in names:
        if path == "-":
            raise CannotCheck(
                "it reads the text from stdin: write the text to a file and name the file"
            )
        if "$" in path or "`" in path:
            raise CannotCheck(
                f"`{path}` is built by the shell, so which file it is cannot be told "
                "from here: name the file by a plain path"
            )
        file = Path(path).expanduser()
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
