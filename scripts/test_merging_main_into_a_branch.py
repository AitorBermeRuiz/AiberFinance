"""`make merge-main` mends the schema hash itself only when the hash is all that
conflicts in store/base.py."""

from merge_main import only_the_hash_conflicts, our_side_of_each_conflict

OURS = 'SCHEMA_SHA256 = "aaa"'
THEIRS = 'SCHEMA_SHA256 = "bbb"'


def test_a_conflict_between_two_hashes_is_mended() -> None:
    text = (
        f"SCHEMA_VERSION = 4\n<<<<<<< HEAD\n{OURS}\n=======\n{THEIRS}\n>>>>>>> main\n"
    )

    assert only_the_hash_conflicts(text)


def test_a_conflict_that_also_holds_the_version_is_left_to_a_person() -> None:
    text = (
        f"<<<<<<< HEAD\nSCHEMA_VERSION = 4\n{OURS}\n=======\n"
        f"SCHEMA_VERSION = 5\n{THEIRS}\n>>>>>>> main\n"
    )

    assert not only_the_hash_conflicts(text)


def test_the_base_section_of_a_diff3_conflict_counts_as_hash_lines() -> None:
    text = (
        f'<<<<<<< HEAD\n{OURS}\n||||||| base\nSCHEMA_SHA256 = "ccc"\n'
        f"=======\n{THEIRS}\n>>>>>>> main\n"
    )

    assert only_the_hash_conflicts(text)


def test_a_file_without_conflicts_is_not_mended() -> None:
    assert not only_the_hash_conflicts(f"SCHEMA_VERSION = 4\n{OURS}\n")


def test_only_the_conflict_is_resolved_and_the_rest_of_the_merge_is_kept() -> None:
    """git merged the lines around the conflict from both sides: they stay as merged."""
    text = (
        "import ours_and_theirs\n"
        f'<<<<<<< HEAD\n{OURS}\n||||||| base\nSCHEMA_SHA256 = "ccc"\n'
        f"=======\n{THEIRS}\n>>>>>>> main\n"
        "def changed_by_main() -> None: ...\n"
    )

    assert our_side_of_each_conflict(text) == (
        f"import ours_and_theirs\n{OURS}\ndef changed_by_main() -> None: ...\n"
    )
