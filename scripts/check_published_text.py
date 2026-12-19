"""Claude Code hook: refuses a `gh` command that would publish a real value from the
private samples.

An issue, a PR or a comment is public the moment `gh` sends it, and no commit is made
for the pre-commit hook to check. `.claude/settings.json` gives this script each Bash
call that runs `gh`, as the JSON Claude Code writes on stdin. Exit code 2 refuses the
call and shows Claude what stderr says: where a value is, never the value.
"""

import json
import shlex
import sys
from collections.abc import Iterator
from itertools import chain, pairwise
from pathlib import Path

from check_private_values import Line, file_lines, refused


def command_lines(command: str) -> Iterator[Line]:
    for number, line in enumerate(command.splitlines(), start=1):
        yield "the command", number, line


def body_files(command: str, folder: Path) -> list[str]:
    """The files the command's --body-file options name, where they exist."""
    # shortcut: a path the shell builds ("$TMP/body.md") and a command shlex cannot split
    # are not followed. Upgrade if a body ever gets through that way.
    try:
        words = shlex.split(command)
    except ValueError:
        return []
    named = [
        path for option, path in pairwise(words) if option in ("--body-file", "-F")
    ]
    named += [
        word.partition("=")[2] for word in words if word.startswith("--body-file=")
    ]
    return [str(folder / path) for path in named if (folder / path).is_file()]


def main() -> int:
    call = json.load(sys.stdin)
    command = call["tool_input"]["command"]
    files = body_files(command, Path(call.get("cwd", ".")))
    return 2 if refused(chain(command_lines(command), file_lines(files))) else 0


if __name__ == "__main__":
    sys.exit(main())
