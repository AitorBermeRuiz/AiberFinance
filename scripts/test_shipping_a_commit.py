"""The `deploy` job of CI is red unless the service answers the commit just shipped, and says
nothing of the server. The network and Docker are stand-ins here: `make containers-check`
ships to real containers."""

import fcntl
import os
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import ship_commit

HOST = "server-of-ana"
ON_SERVER = Path(__file__).parents[1] / "deploy/on_server.sh"


def git(folder: Path, *command: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=Ana", "-c", "user.email=ana@example.com", *command],
        cwd=folder,
        check=True,
        stdout=subprocess.PIPE,
        encoding="utf-8",
    ).stdout.strip()


def checkout(folder: Path) -> str:
    """The least a commit holds to be shipped, with the script the server runs."""
    for path in ("service/app.py", "web/app.ts", "docs/a.md", ".dockerignore"):
        file = folder / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("made up", encoding="utf-8")
    (folder / "deploy").mkdir()
    shutil.copy(ON_SERVER, folder / "deploy")
    git(folder, "init", "--quiet")
    git(folder, "add", ".")
    git(folder, "commit", "--quiet", "--no-verify", "-m", "All")
    return git(folder, "rev-parse", "HEAD")


class Server:
    def __init__(self, folder: Path, programs: Path, commit: str) -> None:
        self.folder = folder
        self.programs = programs
        self.commit = commit
        # Runs what it is told on this machine, as the server would.
        self.program("tailscale", 'shift 2; cd / && exec sh -c "$*"')
        # macOS has no flock. Like the real one, it locks the open file it is handed.
        self.program(
            "flock", 'python3 -c "import fcntl; fcntl.flock($1, fcntl.LOCK_EX)"'
        )
        self.answers('{"commit":"$AIBERFINANCE_COMMIT"}')

    def program(self, name: str, script: str) -> None:
        file = self.programs / name
        file.write_text(f"#!/bin/bash\n{script}\n", encoding="utf-8")
        file.chmod(0o755)

    def answers(self, body: str) -> None:
        escaped = body.replace('"', '\\"')
        self.program(
            "docker",
            f'echo "building on {HOST}" >&2\n'
            f'case "$*" in *" exec "*) echo "{escaped}";; esac',
        )

    def ship(self) -> int:
        return ship_commit.main([self.commit])


@pytest.fixture
def server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Server:
    # A push from a worktree runs this with git pointed at the real repository.
    for variable in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(variable)
    folder, programs = tmp_path / "the app", tmp_path / "bin"
    folder.mkdir()
    programs.mkdir()
    (folder / ".env").write_text("AIBERFINANCE_CAPTURE_TOKEN=dev-token\n", "utf-8")
    commit = checkout(tmp_path / "checkout")
    monkeypatch.chdir(tmp_path / "checkout")
    monkeypatch.setenv("PATH", f"{programs}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("DEPLOY_HOST", HOST)
    monkeypatch.setenv("DEPLOY_USER", "deployer")
    monkeypatch.setenv("DEPLOY_PATH", str(folder))
    monkeypatch.setattr(ship_commit, "ATTEMPTS", 1)
    return Server(folder, programs, commit)


def test_the_commit_replaces_the_code_and_leaves_the_settings(server: Server) -> None:
    gone = server.folder / "service" / "removed.py"
    gone.parent.mkdir()
    gone.touch()

    assert server.ship() == 0

    assert not gone.exists()
    assert (server.folder / "service/app.py").exists()
    assert (server.folder / ".dockerignore").exists()
    assert not (server.folder / "docs").exists()
    assert "dev-token" in (server.folder / ".env").read_text("utf-8")


def test_a_deploy_waits_for_the_one_still_running_on_the_server(server: Server) -> None:
    with (
        ThreadPoolExecutor() as pool,
        (server.folder / "deploy.lock").open("w", encoding="utf-8") as running,
    ):
        fcntl.flock(running, fcntl.LOCK_EX)
        shipped = pool.submit(server.ship)
        time.sleep(1)
        touched = (server.folder / "incoming").exists() or shipped.done()
        fcntl.flock(running, fcntl.LOCK_UN)

        assert not touched
        assert shipped.result(timeout=10) == 0


@pytest.mark.parametrize(
    "answer", ['{"commit":"0123456"}', '{"commit":null}', "[]", "not json", ""]
)
def test_any_other_answer_is_a_failed_deploy(server: Server, answer: str) -> None:
    server.answers(answer)

    assert server.ship() == 1


def test_the_service_is_asked_again_while_the_web_does_not_reach_it(
    server: Server,
) -> None:
    asked = server.programs / "asked"
    server.program(
        "docker",
        f'case "$*" in *" exec "*)\n'
        f'  [ -e "{asked}" ] || {{ touch "{asked}"; exit 1; }}\n'
        '  echo "{\\"commit\\":\\"$AIBERFINANCE_COMMIT\\"}";;\n'
        "esac",
    )

    assert server.ship() == 0


def test_a_server_that_cannot_start_it_keeps_the_reason_to_itself(
    server: Server, capfd: pytest.CaptureFixture[str]
) -> None:
    server.program("docker", f'echo "no space left on {HOST}" >&2; exit 3')

    assert server.ship() == 1

    out, err = capfd.readouterr()
    assert "deploy.log" in out
    assert HOST not in out + err
    assert "no space left" in (server.folder / "deploy.log").read_text("utf-8")


def test_a_server_out_of_reach_or_without_the_folder_is_told_apart(
    server: Server,
    capfd: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DEPLOY_PATH", str(server.folder / "missing"))
    assert server.ship() == 1
    assert "DEPLOY_PATH" in capfd.readouterr().out

    server.program("tailscale", f'echo "cannot reach {HOST}" >&2; exit 255')
    assert server.ship() == 1
    out, err = capfd.readouterr()
    assert "does not let this job in" in out
    assert HOST not in out + err
