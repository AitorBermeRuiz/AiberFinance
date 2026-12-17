"""The lock the end-to-end suite runs under: its ports are fixed, so the suites of two
worktrees take turns."""

import fcntl
import subprocess
import sys
import time
from pathlib import Path

RUN_LOCKED = Path(__file__).with_name("run_locked.py")


def run_locked(lock: Path, *command: str) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [sys.executable, str(RUN_LOCKED), str(lock), *command],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
    )


def test_the_command_runs_and_its_exit_code_is_kept(tmp_path: Path) -> None:
    run = run_locked(tmp_path / "e2e.lock", sys.executable, "-c", "exit(3)")

    assert run.wait(timeout=10) == 3


def test_a_run_waits_while_another_holds_the_lock(tmp_path: Path) -> None:
    lock = tmp_path / "e2e.lock"
    with lock.open("ab") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        run = run_locked(lock, sys.executable, "-c", "print('ran')")
        time.sleep(1)
        assert run.poll() is None

    out, err = run.communicate(timeout=10)
    assert run.returncode == 0
    assert out == "ran\n"
    assert "Waiting for" in err
