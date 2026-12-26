"""Sends a commit to the server, which builds it and starts it: the `deploy` job of CI runs it.

    ship_commit.py COMMIT

The server is in DEPLOY_HOST, DEPLOY_USER and DEPLOY_PATH. This repo's CI logs are public, so
nothing the server or ssh says is printed: the server keeps its side in deploy.log.
"""

import json
import os
import subprocess
import sys
import time
from shlex import quote

from needs_deploy import DEPLOYABLE

ATTEMPTS = 10
NO_FOLDER = 97  # no program on_server.sh runs ends with it
LOST = 255  # ssh's own exit code; any other is the remote command's


def reachable(ssh: list[str]) -> bool:
    """The server takes a moment to learn of a node that has just joined the network."""
    for attempt in range(ATTEMPTS):
        if attempt:
            time.sleep(3)
        try:
            tried = subprocess.run(
                [*ssh, "true"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=15,
                check=False,
            )
        except subprocess.TimeoutExpired:
            continue
        if tried.returncode == 0:
            return True
    return False


def ship(ssh: list[str], folder: str, commit: str) -> str | None:
    """What went wrong, or None when the service answers that it runs the commit."""
    if not reachable(ssh):
        return "The server does not let this job in."
    # A deploy may outlive its connection, so the next one waits for it. The lock lasts as long
    # as on_server.sh, which inherits it.
    remote = (
        f"cd {quote(folder)} || exit {NO_FOLDER}; "
        "exec 9>deploy.lock && flock 9 && "
        "rm -rf incoming && mkdir incoming && tar -xf - -C incoming && "
        f"exec bash incoming/deploy/on_server.sh {quote(commit)}"
    )
    code = subprocess.run(
        ["git", "archive", commit, *DEPLOYABLE], check=True, stdout=subprocess.PIPE
    ).stdout
    done = subprocess.run(
        [*ssh, remote],
        input=code,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if done.returncode == NO_FOLDER:
        return "The folder DEPLOY_PATH names is not on the server."
    if done.returncode == LOST:
        return "The connection with the server was lost."
    if done.returncode != 0:
        return "The server could not start the commit: its deploy.log says why."
    try:
        running = json.loads(done.stdout)["commit"]
    except (ValueError, KeyError, TypeError):
        return "The service did not say which commit it runs."
    if running != commit:
        return "The service runs another commit."
    return None


def main(arguments: list[str]) -> int:
    (commit,) = arguments
    server = f"{os.environ['DEPLOY_USER']}@{os.environ['DEPLOY_HOST']}"
    # Tailscale's ssh knows the server's key from the network itself, and needs none here.
    problem = ship(["tailscale", "ssh", server], os.environ["DEPLOY_PATH"], commit)
    print(problem or f"The service runs {commit}.")
    return 1 if problem else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
