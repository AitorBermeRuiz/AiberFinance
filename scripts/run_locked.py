"""Runs a command holding a lock file: `make e2e` runs the end-to-end suite this way,
under a lock in the git folder every worktree shares, because the suite's ports are
fixed and two suites at once would take each other's.

    run_locked.py LOCK_FILE COMMAND...
"""

import fcntl
import subprocess
import sys


def main(arguments: list[str]) -> int:
    lock_path, *command = arguments
    with open(lock_path, "ab") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(
                f"Waiting for {lock_path}: another checkout is running the end-to-end "
                "suite. (A make already wrapped in lockf on this file never gets it.)",
                file=sys.stderr,
                flush=True,
            )
            fcntl.flock(lock, fcntl.LOCK_EX)
        return subprocess.run(command, check=False).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
