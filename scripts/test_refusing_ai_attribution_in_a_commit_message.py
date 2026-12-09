"""The commit-msg hook, run the way git runs it: on the file holding the message."""

import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).parents[1] / ".githooks" / "commit-msg"
SCISSORS = "# ------------------------ >8 ------------------------"


def run_hook(tmp_path: Path, message: str) -> int:
    message_file = tmp_path / "COMMIT_EDITMSG"
    message_file.write_text(message, encoding="utf-8")
    return subprocess.run([HOOK, message_file], check=False).returncode


@pytest.mark.parametrize(
    "attribution",
    [
        "Co-Authored-By: Ana López G. <ana@example.com>",
        "co-authored-by: Ana López G. <ana@example.com>",
        "🤖 Generated with an assistant",
        "Generated with an assistant",
    ],
)
def test_a_message_with_ai_attribution_is_refused(
    tmp_path: Path, attribution: str
) -> None:
    assert run_hook(tmp_path, f"feat: add the demo\n\n{attribution}\n") == 1


def test_generated_with_inside_a_sentence_passes(tmp_path: Path) -> None:
    message = "feat: a demo store\n\nIts movements are generated with a fixed seed.\n"

    assert run_hook(tmp_path, message) == 0


def test_comments_and_the_diff_under_the_scissors_line_are_ignored(
    tmp_path: Path,
) -> None:
    message = (
        "feat: add the demo\n"
        "# Generated with a commented-out line\n"
        f"{SCISSORS}\n"
        "+Co-Authored-By: Ana López G. <ana@example.com>\n"
        "+🤖 Generated with an assistant\n"
    )

    assert run_hook(tmp_path, message) == 0
