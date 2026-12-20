"""The ignored-files check, run the way the pre-commit hook runs it, on staged changes."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

CHECK = Path(__file__).with_name("check_ignored_files.py")


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # Git exports GIT_DIR and friends to its hooks: under pre-push they would point the
    # commands below at the real repo instead of this temporary one.
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / ".gitignore").write_text(".scratch/\ndesign/\n.env\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def stage(repo: Path, name: str, content: str, *options: str) -> None:
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    subprocess.run(["git", "add", *options, name], cwd=repo, check=True)


def run_check() -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CHECK)],
        capture_output=True,
        encoding="utf-8",
        check=False,
    )


def test_a_force_added_ignored_file_is_refused_by_name(repo: Path) -> None:
    stage(repo, ".scratch/plan/notes.md", "a made-up planning note\n", "--force")
    stage(repo, "design/board.html", "<p>a made-up board</p>\n", "--force")
    stage(repo, "README.md", "made up\n")

    result = run_check()

    assert result.returncode == 1
    assert "  .scratch/plan/notes.md\n" in result.stderr
    assert "  design/board.html\n" in result.stderr
    assert "README.md" not in result.stderr


def test_staged_files_git_does_not_ignore_pass_silently(repo: Path) -> None:
    stage(repo, "README.md", "made up\n")
    (repo / ".env").write_text("TOKEN=made-up\n", encoding="utf-8")  # ignored, unstaged

    result = run_check()

    assert result.returncode == 0
    assert result.stdout + result.stderr == ""
