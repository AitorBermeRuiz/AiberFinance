"""Which pushes to main reach the server: the `changes` job of CI."""

import os
import subprocess
from pathlib import Path
from typing import Any

import needs_deploy
import pytest
from needs_deploy import decide


class Repo:
    """A checkout of main, and what GitHub answers about it and its deploys."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.last_deploy: tuple[str, str] | None = None
        self.git("init", "--quiet", "--initial-branch=main")

    def git(self, *command: str) -> str:
        return subprocess.run(
            [
                "git",
                "-c",
                "user.name=Ana",
                "-c",
                "user.email=ana@example.com",
                *command,
            ],
            cwd=self.folder,
            check=True,
            stdout=subprocess.PIPE,
            encoding="utf-8",
        ).stdout.strip()

    def push(self, path: str, text: str) -> str:
        file = self.folder / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "--quiet", "--no-verify", "-m", path)
        return self.head()

    def head(self) -> str:
        return self.git("rev-parse", "HEAD")

    def github(self, path: str) -> Any:
        if path == "commits/main":
            return {"sha": self.head()}
        if path == "deployments?environment=production&per_page=1":
            return [{"id": 7, "sha": self.last_deploy[0]}] if self.last_deploy else []
        assert path == "deployments/7/statuses?per_page=1"
        assert self.last_deploy
        return [{"state": self.last_deploy[1]}]


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Repo:
    # A push from a worktree runs this with git pointed at the real repository.
    for variable in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(variable)
    repo = Repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(needs_deploy, "github", repo.github)
    return repo


def deploys(commit: str) -> bool:
    return decide(commit, "production")[0]


def test_the_first_push_is_deployed(repo: Repo) -> None:
    assert deploys(repo.push("docs/a.md", "a"))


@pytest.mark.parametrize(
    ("path", "deployed"),
    [
        ("service/src/a.py", True),
        ("web/src/a.ts", True),
        ("deploy/compose.yaml", True),
        (".dockerignore", True),
        ("docs/a.md", False),
        ("scripts/a.py", False),
    ],
)
def test_only_a_change_to_what_runs_there_is_deployed(
    repo: Repo, path: str, deployed: bool
) -> None:
    repo.last_deploy = (repo.push("service/src/b.py", "b"), "success")

    assert deploys(repo.push(path, "a")) is deployed


def test_a_change_whose_own_run_never_deployed_goes_with_the_next_push(
    repo: Repo,
) -> None:
    repo.last_deploy = (repo.push("service/src/a.py", "a"), "success")
    repo.push("service/src/a.py", "b")

    assert deploys(repo.push("docs/a.md", "a"))


def test_reverting_a_failed_deploy_is_deployed(repo: Repo) -> None:
    repo.push("service/src/a.py", "good")
    repo.last_deploy = (repo.push("service/src/a.py", "bad"), "failure")

    assert deploys(repo.push("service/src/a.py", "good"))


def test_an_old_run_repeated_does_not_take_the_server_back(repo: Repo) -> None:
    old = repo.push("service/src/a.py", "a")
    repo.last_deploy = (repo.push("service/src/a.py", "b"), "success")

    assert not deploys(old)


def test_a_deployed_commit_the_history_lost_does_not_stop_a_deploy(repo: Repo) -> None:
    repo.last_deploy = ("0" * 40, "success")

    assert deploys(repo.push("docs/a.md", "a"))
