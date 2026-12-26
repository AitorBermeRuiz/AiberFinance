"""Decides whether this push to main has to be deployed: the `changes` job of CI runs it.

    needs_deploy.py ENVIRONMENT

It compares with what was deployed last and not with the previous push: a change whose own
run went red, or was replaced by a newer one, is still waiting to be deployed.
"""

import json
import os
import subprocess
import sys
from typing import Any

DEPLOYABLE = ("service", "web", "deploy", ".dockerignore")


def github(path: str) -> Any:
    answer = subprocess.run(
        ["gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/{path}"],
        check=True,
        stdout=subprocess.PIPE,
        encoding="utf-8",
    )
    return json.loads(answer.stdout)


def decide(commit: str, environment: str) -> tuple[bool, str]:
    # Running an old run again would take the server back in time, without a revert.
    if github("commits/main")["sha"] != commit:
        return False, "main has a newer commit, whose own run decides."
    deployments = github(f"deployments?environment={environment}&per_page=1")
    if not deployments:
        return True, "Nothing has been deployed yet."
    last = deployments[0]
    statuses = github(f"deployments/{last['id']}/statuses?per_page=1")
    # A failed deploy may have left the server on its commit, so even the revert that
    # brings back the code before it has to be deployed.
    if not statuses or statuses[0]["state"] != "success":
        return True, "The last deploy did not succeed."
    # It also fails, and so deploys, when the history no longer holds that commit.
    same = subprocess.run(
        ["git", "diff", "--quiet", last["sha"], commit, "--", *DEPLOYABLE],
        check=False,
    )
    if same.returncode == 0:
        return False, "Nothing deployable changed since the last deploy."
    return True, "Something deployable changed since the last deploy."


def main(arguments: list[str]) -> int:
    (environment,) = arguments
    needed, reason = decide(os.environ["GITHUB_SHA"], environment)
    print(reason)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        print(f"deploy={str(needed).lower()}", file=output)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
