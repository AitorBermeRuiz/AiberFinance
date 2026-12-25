"""A deploy as the `deploy` job of CI makes it, to a folder of this machine instead of the
server: `make containers-check`."""

import json
import os
import shutil
import subprocess
import urllib.request
from pathlib import Path

REPO = Path(__file__).parents[1]
PORT = 8083


def git(*command: str) -> str:
    return subprocess.run(
        ["git", *command],
        cwd=REPO,
        check=True,
        stdout=subprocess.PIPE,
        encoding="utf-8",
    ).stdout.strip()


def test_the_server_builds_the_commit_and_the_service_reports_it(
    tmp_path: Path,
) -> None:
    # The working tree as a commit of no branch, or HEAD when nothing changed in it.
    commit = git("stash", "create") or git("rev-parse", "HEAD")
    server, programs = tmp_path / "server", tmp_path / "bin"
    server.mkdir()
    programs.mkdir()
    (server / ".env").write_text(
        f"AIBERFINANCE_CAPTURE_TOKEN=dev-token\nAIBERFINANCE_WEB_PORT={PORT}\n"
        # It must not choose the project, and with it the store.
        "COMPOSE_PROJECT_NAME=another\n",
        "utf-8",
    )
    tailscale = programs / "tailscale"
    tailscale.write_text('#!/bin/sh\nshift 2; cd / && exec sh -c "$*"\n', "utf-8")
    tailscale.chmod(0o755)
    if not shutil.which("flock"):  # macOS
        flock = programs / "flock"
        flock.write_text(
            "#!/bin/sh\n"
            'exec python3 -c "import fcntl; fcntl.flock($1, fcntl.LOCK_EX)"\n',
            "utf-8",
        )
        flock.chmod(0o755)
    env = os.environ | {
        "PATH": f"{programs}{os.pathsep}{os.environ['PATH']}",
        "DEPLOY_HOST": "server",
        "DEPLOY_USER": "deployer",
        "DEPLOY_PATH": str(server),
        "DEPLOY_PROJECT": "aiberfinance-ship",
    }
    try:
        shipped = subprocess.run(
            ["python3", "scripts/ship_commit.py", commit],
            cwd=REPO,
            env=env,
            stdout=subprocess.PIPE,
            encoding="utf-8",
            check=False,
        )
        log = server / "deploy.log"
        assert shipped.returncode == 0, shipped.stdout + (
            log.read_text("utf-8") if log.exists() else ""
        )
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/deploy") as answer:
            assert json.load(answer) == {"commit": commit}
        volumes = subprocess.run(
            ["docker", "volume", "ls", "--format", "{{.Name}}"],
            check=True,
            stdout=subprocess.PIPE,
            encoding="utf-8",
        ).stdout.split()
        assert "aiberfinance-ship_store" in volumes
        assert "another_store" not in volumes
    finally:
        subprocess.run(
            ["docker", "compose", "-p", "aiberfinance-ship", "--env-file", ".env", "-f", "deploy/compose.yaml",
             "down", "--volumes", "--rmi", "local"],
            cwd=server,
            env=env,
            check=False,
        )  # fmt: skip
