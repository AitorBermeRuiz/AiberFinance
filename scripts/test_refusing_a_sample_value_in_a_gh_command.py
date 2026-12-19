"""The published-text check, run the way Claude Code runs a hook: the Bash call it is
about to make arrives as JSON on stdin, and exit code 2 refuses it."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

CHECK = Path(__file__).with_name("check_published_text.py")
# Made-up notices in the shape the real ones take.
NOTICES = (
    "03/11/26, 13:46: Openbank info: pago con tu tarjeta **0000 el 03/11 13:45 por "
    "31,07 EUR en FERRETERIA INVENTADA ES.\n"
    "Has recibido un Bizum de 18,22  EUR de Lucía Ejemplo P. por Cena\n"
)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # Git exports GIT_DIR and friends to its hooks: under pre-push they would point the
    # commands below at the real repo instead of this temporary one.
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    folder = tmp_path / ".scratch" / "samples"
    folder.mkdir(parents=True)
    (folder / "notices.txt").write_text(NOTICES, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def run_hook(repo: Path, command: str) -> subprocess.CompletedProcess[str]:
    call = {"tool_name": "Bash", "cwd": str(repo), "tool_input": {"command": command}}
    return subprocess.run(
        [sys.executable, str(CHECK)],
        input=json.dumps(call),
        capture_output=True,
        encoding="utf-8",
        check=False,
    )


def test_a_gh_command_holding_a_sample_value_is_refused_without_repeating_it(
    repo: Path,
) -> None:
    command = 'gh issue create --title "Read the notice" --body "First line\nIt paid 31,07 EUR"'

    result = run_hook(repo, command)

    assert result.returncode == 2
    assert "the command:2:" in result.stderr
    assert "appears in a real sample: invent another" in result.stderr
    assert "31,07" not in result.stderr + result.stdout


@pytest.mark.parametrize(
    "option", ["--body-file pr-body.md", "--body-file=pr-body.md", "-F pr-body.md"]
)
def test_the_file_a_body_file_option_names_is_checked(repo: Path, option: str) -> None:
    body = "## What\n\nReads a Bizum of 18,22 EUR.\n"
    (repo / "pr-body.md").write_text(body, encoding="utf-8")

    result = run_hook(repo, f'gh pr create --base main --title "Read it" {option}')

    assert result.returncode == 2
    assert "pr-body.md:3:" in result.stderr
    assert "18,22" not in result.stderr + result.stdout


def test_a_gh_command_with_made_up_values_passes_silently(repo: Path) -> None:
    (repo / "pr-body.md").write_text("Reads a Bizum of 18,23 EUR.\n", encoding="utf-8")
    command = 'gh pr create --title "It paid 31,08 EUR" --body-file pr-body.md'

    result = run_hook(repo, command)

    assert result.returncode == 0
    assert result.stdout + result.stderr == ""
