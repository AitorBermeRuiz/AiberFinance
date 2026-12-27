"""Which pushes to main are checked again: the `quick` job of CI."""

import os
import subprocess
from pathlib import Path
from typing import Any

import needs_checks
import pytest
from needs_checks import decide


class Repo:
    """A checkout with main and a pull request's branch, and the checks GitHub ran."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.conclusions: dict[str, list[str | None]] = {
            "check": ["success"],
            "containers": ["success"],
        }
        self.git("init", "--quiet", "--initial-branch=main")
        self.commit("a.md", "a")
        self.git("switch", "--quiet", "--create", "branch")
        self.checked = self.commit("b.md", "b")

    def git(self, *command: str) -> str:
        identity = ["-c", "user.name=Ana", "-c", "user.email=ana@example.com"]
        return subprocess.run(
            ["git", *identity, *command],
            cwd=self.folder,
            check=True,
            stdout=subprocess.PIPE,
            encoding="utf-8",
        ).stdout.strip()

    def commit(self, path: str, text: str) -> str:
        (self.folder / path).write_text(text, encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "--quiet", "--no-verify", "-m", path)
        return self.git("rev-parse", "HEAD")

    def merge(self, *options: str) -> str:
        self.git("switch", "--quiet", "main")
        self.git("merge", "--quiet", "--no-verify", *options, "branch")
        return self.git("rev-parse", "HEAD")

    def github(self, path: str) -> Any:
        for check, conclusions in self.conclusions.items():
            if path == (
                f"commits/{self.checked}/check-runs?check_name={check}&filter=all"
            ):
                runs = [
                    {"conclusion": c, "started_at": f"2026-01-01T00:00:0{second}Z"}
                    for second, c in enumerate(conclusions)
                ]
                # GitHub gives the newest first.
                return {"check_runs": runs[::-1]}
        raise AssertionError(path)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Repo:
    # A push from a worktree runs this with git pointed at the real repository.
    for variable in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(variable)
    repo = Repo(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(needs_checks, "github", repo.github)
    return repo


def checked_again(commit: str) -> bool:
    return decide(commit)[0]


def test_a_pull_request_that_was_up_to_date_is_not_checked_twice(repo: Repo) -> None:
    assert not checked_again(repo.merge("--no-ff"))


@pytest.mark.parametrize(
    ("conclusions", "again"),
    [(["failure", "success"], False), (["success", "failure"], True)],
)
def test_the_last_time_a_check_ran_is_what_counts(
    repo: Repo, conclusions: list[str | None], again: bool
) -> None:
    repo.conclusions["check"] = conclusions

    assert checked_again(repo.merge("--no-ff")) is again


def test_a_pull_request_main_had_moved_past_is_checked_again(repo: Repo) -> None:
    repo.git("switch", "--quiet", "main")
    repo.commit("c.md", "c")

    assert checked_again(repo.merge("--no-ff"))


def test_a_merge_edited_by_hand_is_checked_again(repo: Repo) -> None:
    repo.merge("--no-ff")
    (repo.folder / "b.md").write_text("edited", encoding="utf-8")
    repo.git("commit", "--quiet", "--no-verify", "--all", "--amend", "--no-edit")

    assert checked_again(repo.git("rev-parse", "HEAD"))


@pytest.mark.parametrize("check", ["check", "containers"])
@pytest.mark.parametrize("conclusions", [[], [None], ["failure"], ["skipped"]])
def test_a_pull_request_merged_without_its_checks_is_checked(
    repo: Repo, check: str, conclusions: list[str | None]
) -> None:
    repo.conclusions[check] = conclusions
    assert checked_again(repo.merge("--no-ff"))


def test_a_direct_push_is_checked(repo: Repo) -> None:
    assert checked_again(repo.merge("--ff-only"))
