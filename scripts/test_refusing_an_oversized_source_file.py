"""The pre-commit size check, run the way the hook runs it, on staged changes."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

CHECK = Path(__file__).with_name("check_file_size.py")
# The limit is about 5,000 tokens, estimated as bytes divided by four.
AT_LIMIT = "x" * 20_000
OVER_LIMIT = "x" * 20_004


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # Git exports GIT_DIR and friends to its hooks: under pre-push they would point the
    # commands below at the real repo instead of this temporary one.
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def stage(repo: Path, name: str, content: str) -> None:
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    subprocess.run(["git", "add", name], cwd=repo, check=True)


def commit(repo: Path) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
        + ["commit", "-qm", "x"],
        cwd=repo,
        check=True,
    )


def run_check(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CHECK), *arguments],
        capture_output=True,
        encoding="utf-8",
        check=False,
    )


def test_an_oversized_source_file_is_refused_by_name_and_size(repo: Path) -> None:
    stage(repo, "service/src/aiberfinance/big.py", OVER_LIMIT)
    stage(repo, "service/src/aiberfinance/fits.py", AT_LIMIT)

    result = run_check()

    assert result.returncode == 1
    assert (
        "service/src/aiberfinance/big.py: 20,004 bytes, ~5,001 tokens" in result.stderr
    )
    assert "fits.py" not in result.stderr


@pytest.mark.parametrize(
    "name",
    [
        "GLOSSARY.md",
        "docs/adr/0001-almacen-e-interfaz-propios.md",
        "service/tests/test_capturing_a_notice_as_a_pending_movement.py",
        "scripts/test_refusing_an_oversized_source_file.py",
        "web/e2e/a-confirmed-card-purchase-counts-in-the-budget.spec.ts",
        "web/src/format/cents.test.ts",
        "web/src/screens/inbox/InboxScreen.test.tsx",
        "service/uv.lock",
        "web/package-lock.json",
        "web/src/api/schema.ts",
        "service/src/aiberfinance/schema.sql",
    ],
)
def test_docs_tests_lock_files_generated_code_and_sql_are_exempt(
    repo: Path, name: str
) -> None:
    stage(repo, name, OVER_LIMIT)

    assert run_check().returncode == 0


def test_a_binary_file_is_not_measured(repo: Path) -> None:
    stage(repo, "web/public/icon.png", "\0" + OVER_LIMIT)

    assert run_check().returncode == 0


def test_only_the_staged_content_is_measured(repo: Path) -> None:
    stage(repo, "service/src/aiberfinance/grows.py", "small\n")
    (repo / "service/src/aiberfinance/grows.py").write_text(
        OVER_LIMIT, encoding="utf-8"
    )

    assert run_check().returncode == 0


def test_a_file_at_the_limit_passes(repo: Path) -> None:
    stage(repo, "service/src/aiberfinance/fits.py", AT_LIMIT)

    assert run_check().returncode == 0


def test_the_working_tree_mode_measures_changed_and_new_files_unstaged(
    repo: Path,
) -> None:
    """`make fix` runs it, so an oversized file shows before the commit refuses it."""
    stage(repo, "service/src/aiberfinance/grows.py", "small\n")
    commit(repo)
    (repo / "service/src/aiberfinance/grows.py").write_text(
        OVER_LIMIT, encoding="utf-8"
    )
    (repo / "web").mkdir()
    (repo / "web/New.tsx").write_text(OVER_LIMIT, encoding="utf-8")

    result = run_check("--worktree")

    assert result.returncode == 1
    assert "service/src/aiberfinance/grows.py: 20,004 bytes" in result.stderr
    assert "web/New.tsx: 20,004 bytes" in result.stderr


def test_a_link_to_a_folder_is_not_measured_in_the_working_tree(repo: Path) -> None:
    """A skill's folder is linked from `.claude/skills`, and a folder has no bytes."""
    stage(repo, "README.md", "small\n")
    commit(repo)
    (repo / "skills").mkdir()
    (repo / "linked").symlink_to("skills")

    assert run_check("--worktree").returncode == 0
