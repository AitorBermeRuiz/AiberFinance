"""The private-values check, run the way the hooks run it, on a made-up sample folder."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

CHECK = Path(__file__).with_name("check_private_values.py")
# Made-up samples in the shapes the real ones take: a chat export of notices, a
# statement that is an HTML table named .xls, and an alert email.
NOTICES = (
    "Openbank\n"
    "03/11/26, 13:46: Openbank info: pago con tu tarjeta **0000 el 03/11 13:45 por "
    "31,07 EUR en FERRETERIA INVENTADA ES.\n"
    "Has recibido un Bizum de 18,22  EUR de Lucía Ejemplo P. por Cena\n"
)
STATEMENT = (
    "<table><tr><td>02/11/2026</td><td>RECIBO LUZ EJEMPLO N&ordm; 123456789</td>"
    "<td>TARJETA 000000</td><td>0,00</td>"
    "<td>-1.530,44</td></tr></table>"
)
EMAIL = (
    "From: banco@example.com\r\nSubject: Aviso\r\nContent-Type: text/html\r\n\r\n"
    "<p>Transferencia de <b>77,13</b> euros</p>\r\n"
)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # Git exports GIT_DIR and friends to its hooks: under pre-push they would point the
    # commands below at the real repo instead of this temporary one.
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def samples(repo: Path) -> None:
    folder = repo / ".scratch" / "samples"
    folder.mkdir(parents=True)
    (folder / "notices.txt").write_text(NOTICES, encoding="utf-8")
    (folder / "statement.xls").write_text(STATEMENT, encoding="iso-8859-1")
    (folder / "alert.eml").write_text(EMAIL, encoding="utf-8")
    (repo / ".gitignore").write_text(".scratch/\n", encoding="utf-8")


def stage(repo: Path, name: str, content: str) -> None:
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    subprocess.run(["git", "add", name], cwd=repo, check=True)


def run_check(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CHECK), *arguments],
        capture_output=True,
        encoding="utf-8",
        check=False,
    )


@pytest.mark.parametrize(
    "line",
    [
        "pago por 31,07 EUR",  # an amount from a notice
        "amount = 31.07",  # the same amount, written with a point
        "importe: -1530,44",  # an amount from a statement, without its thousands dot
        "un Bizum de 77,13 EUR",  # an amount from an email
        "recibo 123456789",  # a long number
        'merchant = "Ferreteria Inventada ES"',  # a merchant, in another case
        "de Lucía Ejemplo P. por",  # a contact
    ],
)
@pytest.mark.usefixtures("samples")
def test_a_staged_line_holding_a_sample_value_is_refused_by_file_and_line(
    repo: Path, line: str
) -> None:
    stage(repo, "service/tests/test_reading.py", f"first line\n{line}\n")

    result = run_check()

    assert result.returncode == 1
    assert "service/tests/test_reading.py:2:" in result.stderr
    assert "appears in a real sample: invent another" in result.stderr


@pytest.mark.usefixtures("samples")
def test_the_refusal_does_not_repeat_the_value(repo: Path) -> None:
    stage(repo, "notes.md", "recibo 123456789 de 31,07\n")

    result = run_check()

    assert result.returncode == 1
    assert "123456789" not in result.stderr + result.stdout
    assert "31,07" not in result.stderr + result.stdout


@pytest.mark.usefixtures("samples")
def test_staged_lines_holding_no_sample_value_pass(repo: Path) -> None:
    # Another amount, a version number that only starts like one, a shorter number, and
    # the zeros that stand for a made-up number or for no money.
    lines = ["pago por 31,08 EUR", "ruff>=0.31.07.1", "recibo 12345", "000000", "0,00"]
    stage(repo, "notes.md", "\n".join(lines) + "\n")

    assert run_check().returncode == 0


@pytest.mark.usefixtures("samples")
def test_only_the_added_lines_are_checked(repo: Path) -> None:
    stage(repo, "notes.md", "pago por 31,07 EUR\n")
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.com",
            "commit",
            "-qm",
            "x",
        ],
        cwd=repo,
        check=True,
    )
    stage(repo, "notes.md", "pago por 31,07 EUR\nand a new line\n")

    assert run_check().returncode == 0


@pytest.mark.usefixtures("samples")
def test_a_file_given_by_path_is_checked_whole(repo: Path) -> None:
    """The commit-msg hook gives the message's file; a PR body is checked the same way."""
    message = repo / "COMMIT_EDITMSG"
    message.write_text("fix: read the notice\n\nIt paid 18,22 EUR.\n", encoding="utf-8")

    result = run_check(str(message))

    assert result.returncode == 1
    assert "COMMIT_EDITMSG:3:" in result.stderr

    message.write_text("fix: read the notice\n\nIt paid 18,23 EUR.\n", encoding="utf-8")
    assert run_check(str(message)).returncode == 0


@pytest.mark.usefixtures("samples")
def test_the_whole_repo_mode_checks_every_tracked_file(repo: Path) -> None:
    stage(repo, "notes.md", "pago por 31,07 EUR\n")
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.com",
            "commit",
            "-qm",
            "x",
        ],
        cwd=repo,
        check=True,
    )

    assert run_check().returncode == 0
    result = run_check("--all")
    assert result.returncode == 1
    assert "notes.md:1:" in result.stderr


def test_without_a_sample_folder_everything_passes_silently(repo: Path) -> None:
    stage(repo, "notes.md", "pago por 31,07 EUR\n")

    result = run_check()

    assert result.returncode == 0
    assert result.stdout + result.stderr == ""


@pytest.mark.usefixtures("samples")
def test_a_worktree_is_checked_against_the_samples_of_the_main_checkout(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The samples are git-ignored, so a worktree has none of its own."""
    stage(repo, "notes.md", "nothing yet\n")
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.com",
            "commit",
            "-qm",
            "x",
        ],
        cwd=repo,
        check=True,
    )
    worktree = repo.parent / (repo.name + "-worktree")
    subprocess.run(
        ["git", "worktree", "add", "-q", str(worktree)], cwd=repo, check=True
    )
    monkeypatch.chdir(worktree)
    stage(worktree, "notes.md", "pago por 31,07 EUR\n")

    assert run_check().returncode == 1


@pytest.mark.usefixtures("samples")
def test_the_working_tree_mode_checks_unstaged_lines_and_new_files(repo: Path) -> None:
    """`make fix` runs it, so a sample value shows before the commit refuses it."""
    stage(repo, "notes.md", "nothing yet\n")
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
        + ["commit", "-qm", "x"],
        cwd=repo,
        check=True,
    )
    (repo / "notes.md").write_text("nothing yet\npago por 31,07 EUR\n", "utf-8")
    (repo / "new.md").write_text("recibo 123456789\n", "utf-8")

    result = run_check("--worktree")

    assert result.returncode == 1
    assert "notes.md:2:" in result.stderr
    assert "new.md:1:" in result.stderr
    assert ".scratch" not in result.stderr  # the ignored samples are not checked


@pytest.mark.usefixtures("samples")
def test_a_link_to_a_folder_is_passed_over(repo: Path) -> None:
    """A skill's folder is linked from `.claude/skills`: its files are read as such."""
    stage(repo, "skills/one/SKILL.md", "nothing yet\n")
    (repo / "linked").symlink_to("skills/one")
    subprocess.run(["git", "add", "linked"], cwd=repo, check=True)

    assert run_check("--all").returncode == 0
