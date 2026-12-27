"""Decides whether this push to main has to be checked again: the `quick` job of CI runs it.

Merging a pull request that was up to date with main leaves main with exactly the files its own
run checked, so checking them again would spend GitHub's minutes to learn nothing. Anything
else is checked: a pull request main had moved past, a merge edited by hand, a direct push.
"""

import os
import subprocess
import sys

from needs_deploy import github

# What a deploy waits for. CI gives these jobs another name in a pull request that does not go
# to main, because GitHub tests it merged into its own base.
CHECKS = ("check", "containers")


def git(*command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *command], check=False, stdout=subprocess.PIPE, encoding="utf-8"
    )


def passed(commit: str, check: str) -> bool:
    found = github(f"commits/{commit}/check-runs?check_name={check}&filter=all")
    runs = sorted(found["check_runs"], key=lambda run: run["started_at"])
    return bool(runs) and runs[-1]["conclusion"] == "success"


def decide(commit: str) -> tuple[bool, str]:
    parents = git("show", "--no-patch", "--format=%P", commit).stdout.split()
    if len(parents) != 2:
        return True, "Not the merge of a pull request."
    main, branch = parents
    if git("merge-base", "--is-ancestor", main, branch).returncode != 0:
        return True, "Main had commits the pull request was not checked with."
    if git("diff", "--quiet", branch, commit).returncode != 0:
        return True, "The merge changed what the pull request had."
    if not all(passed(branch, check) for check in CHECKS):
        return True, "The pull request was merged before its checks passed."
    return False, "The pull request's own run checked these same files."


def main() -> int:
    needed, reason = decide(os.environ["GITHUB_SHA"])
    print(reason)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        print(f"checks={str(needed).lower()}", file=output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
