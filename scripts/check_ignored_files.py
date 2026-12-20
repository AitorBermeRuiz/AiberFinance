"""Pre-commit check: refuse a staged file that .gitignore ignores.

`.gitignore` alone keeps the private folders (`.scratch/`, `design/`) and `.env` out of
this public repo, and `git add --force` gets past it. A planning note need hold no value
the private-values check knows, so here the path is what is refused.
"""

import sys

from check_file_size import git

HOW_TO_FIX = """
They are private or generated, and this repo is public: unstage each one with
`git restore --staged <path>` and commit again. Do not bypass this with --no-verify."""


def ignored_in_the_index() -> list[str]:
    output = git("ls-files", "--cached", "--ignored", "--exclude-standard", "-z")
    return [path for path in output.decode().split("\0") if path]


def main() -> int:
    found = ignored_in_the_index()
    if not found:
        return 0
    print("pre-commit: staged files that .gitignore ignores:\n", file=sys.stderr)
    for path in found:
        print(f"  {path}", file=sys.stderr)
    print(HOW_TO_FIX, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
