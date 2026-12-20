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


@pytest.mark.parametrize(
    "option",
    [
        "--input note.md",
        "-F body=@note.md",
        "--field body=@note.md",
        "--field=body=@note.md",
        "-Fbody=@note.md",
    ],
)
def test_the_file_a_gh_api_call_reads_its_payload_from_is_checked(
    repo: Path, option: str
) -> None:
    (repo / "note.md").write_text("Reads a Bizum of 18,22 EUR.\n", encoding="utf-8")

    result = run_hook(repo, f"gh api repos/o/r/issues/1/comments -X POST {option}")

    assert result.returncode == 2
    assert "note.md:1:" in result.stderr


def test_a_field_written_in_the_command_and_another_programs_option_are_no_files(
    repo: Path,
) -> None:
    command = 'gh api repos/o/r/issues -F per_page=100 | grep -F "Read it"'

    result = run_hook(repo, command)

    assert result.returncode == 0
    assert result.stdout + result.stderr == ""


def test_a_relative_body_file_after_a_change_of_directory_is_refused(
    repo: Path,
) -> None:
    (repo / "drafts").mkdir()
    (repo / "drafts" / "body.md").write_text("It paid 31,07 EUR.\n", encoding="utf-8")

    relative = run_hook(repo, "cd drafts && gh issue comment 1 --body-file body.md")
    absolute = run_hook(
        repo, f"cd drafts && gh issue comment 1 --body-file {repo}/drafts/body.md"
    )

    assert relative.returncode == 2
    assert "name the file by its absolute path" in relative.stderr
    assert absolute.returncode == 2
    assert "drafts/body.md:1:" in absolute.stderr


@pytest.mark.parametrize(
    ("command", "says"),
    [
        ("gh issue comment 1 --body-file nowhere.md", "cannot be read from here"),
        (
            'gh issue comment 1 --body-file "$NO_SUCH_FOLDER/body.md"',
            "built by the shell",
        ),
        ('BODY=body.md; gh issue comment 1 --body-file "$BODY"', "built by the shell"),
        ("cat body.md | gh issue comment 1 --body-file -", "from stdin"),
        ('echo "unclosed && gh issue comment 1 -F body.md', "cannot be split"),
    ],
)
def test_a_command_whose_published_file_cannot_be_read_is_refused(
    repo: Path, command: str, says: str
) -> None:
    result = run_hook(repo, command)

    assert result.returncode == 2
    assert says in result.stderr


@pytest.mark.parametrize(
    ("arguments", "name"),
    [
        ("--body-file body=draft.md", "body=draft.md"),  # a name, not a gh api field
        ("-F body=draft.md", "body=draft.md"),
        ("-Fnote.md", "note.md"),  # attached to the short option
        ("--body-file body.lock", "body.lock"),  # exempt in a commit, published anyway
    ],
)
def test_a_body_file_is_checked_however_it_is_named(
    repo: Path, arguments: str, name: str
) -> None:
    (repo / name).write_text("It paid 31,07 EUR.\n", encoding="utf-8")

    result = run_hook(repo, f"gh issue comment 1 {arguments}")

    assert result.returncode == 2
    assert f"{name}:1:" in result.stderr


def test_a_quoted_argument_that_looks_like_an_operator_does_not_hide_the_body_file(
    repo: Path,
) -> None:
    (repo / "body.md").write_text("It paid 31,07 EUR.\n", encoding="utf-8")

    result = run_hook(repo, 'gh issue create --title "|" --body-file body.md')

    assert result.returncode == 2
    assert "body.md:1:" in result.stderr
