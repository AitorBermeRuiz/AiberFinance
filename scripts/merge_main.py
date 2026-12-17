"""Merges origin/main into the branch checked out, mending the conflicts no person needs
to read: the API types, which are generated again, and the schema hash both sides
recorded, which is recorded again. Any other conflict stops it with the files listed;
resolve them, `git add` them, and run it again to finish the merge.

Run it from the repo root as `make merge-main`; it commits the merge and never pushes.
"""

import re
import subprocess
import sys
from pathlib import Path

API_TYPES = "web/src/api/schema.ts"
STORE_BASE = "service/src/aiberfinance/store/base.py"
SCHEMA = (
    "service/src/aiberfinance/schema.sql",
    "service/src/aiberfinance/built_in.sql",
)
_HASH_LINE = re.compile(r'^SCHEMA_SHA256 = "[0-9a-f]*"$')


def only_the_hash_conflicts(text: str) -> bool:
    """Whether a file has conflicts, and every line inside them is a SCHEMA_SHA256 line."""
    inside = found = False
    for line in text.splitlines():
        if line.startswith("<<<<<<< "):
            inside = found = True
        elif line.startswith(">>>>>>> "):
            inside = False
        elif (
            inside
            and line != "======="
            and not line.startswith("||||||| ")
            and not _HASH_LINE.match(line)
        ):
            return False
    return found


def our_side_of_each_conflict(text: str) -> str:
    """The file as git merged it, with each conflict replaced by this branch's side: the
    lines git merged around the conflicts, from both sides, stay."""
    kept, side = [], "merged"
    for line in text.splitlines(keepends=True):
        if line.startswith("<<<<<<< "):
            side = "ours"
        elif line.startswith("||||||| ") or line.rstrip("\n") == "=======":
            side = "theirs"  # the base section, if any, then theirs: both dropped
        elif line.startswith(">>>>>>> "):
            side = "merged"
        elif side != "theirs":
            kept.append(line)
    return "".join(kept)


def git(*arguments: str) -> str:
    return subprocess.run(
        ["git", *arguments], check=True, capture_output=True, encoding="utf-8"
    ).stdout


def changes_schema(base: str, commit: str) -> bool:
    compared = ["git", "diff", "--quiet", base, commit, "--", *SCHEMA]
    return subprocess.run(compared, check=False).returncode == 1


def conflicted() -> list[str]:
    return git("diff", "--name-only", "--diff-filter=U").split()


def main() -> int:
    merge_head = Path(git("rev-parse", "--git-path", "MERGE_HEAD").strip())
    if not merge_head.exists():
        if git("status", "--porcelain", "--untracked-files=no"):
            print(
                "merge-main: commit or set aside your changes first.", file=sys.stderr
            )
            return 1
        git("fetch", "-q", "origin", "main")
        merged = subprocess.run(
            ["git", "merge", "--no-commit", "--no-ff", "-q", "origin/main"],
            check=False,
        )
        if not merge_head.exists():
            # Up to date (0), or git refused to start, as over an untracked file it would
            # overwrite: it said why.
            return merged.returncode
    for path in conflicted():
        if path == API_TYPES:
            git("checkout", "--theirs", path)  # generated again below
        elif path == STORE_BASE and only_the_hash_conflicts(
            text := Path(path).read_text("utf-8")
        ):
            Path(path).write_text(
                our_side_of_each_conflict(text), "utf-8"
            )  # recorded again below
        else:
            continue
        git("add", path)
    if left := conflicted():
        print(
            "merge-main: resolve these, `git add` them, and run it again:",
            *left,
            sep="\n  ",
            file=sys.stderr,
        )
        return 1
    make = ["make", "--no-print-directory"]
    subprocess.run([*make, "api-types"], check=True)
    base = git("merge-base", "HEAD", "MERGE_HEAD").strip()
    if changes_schema(base, "HEAD") and changes_schema(base, "MERGE_HEAD"):
        subprocess.run([*make, "schema-hash"], check=True)
    subprocess.run([*make, "fix"], check=True)
    git("add", "-u")
    git("commit", "--no-edit", "-q")
    print("Merged origin/main. Run make check before pushing.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
