import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest
from conftest import CAPTURE_TOKEN, DEMO_STARTUP_DATA, NOW
from fastapi.testclient import TestClient

from aiberfinance.api import create_app
from aiberfinance.store import Store
from aiberfinance.store.base import SCHEMA_VERSION
from aiberfinance.store.replacing import replace_store


def _service(store: Path) -> TestClient:
    return TestClient(
        create_app(
            store,
            capture_token=CAPTURE_TOKEN,
            startup_data=DEMO_STARTUP_DATA,
            now=lambda: NOW,
        )
    )


def _spend(api: TestClient, cents: int) -> None:
    answer = api.post(
        "/api/movements",
        json={
            "account": "Efectivo",
            "date": "2026-11-04",
            "amount_cents": -cents,
            "category": "Ocio",
        },
    )
    assert answer.status_code == 200, answer.text


def _spent(store: Path) -> int:
    with _service(store) as api:
        budget = api.get("/api/budget", params={"month": "2026-11"}).json()
    return sum(c["spent_cents"] for c in budget["categories"])


def _restore(content: bytes, store: Path) -> "subprocess.CompletedProcess[bytes]":
    return subprocess.run(
        [sys.executable, "-m", "aiberfinance.backups.restore"],
        input=content,
        env=os.environ | {"AIBERFINANCE_STORE": str(store)},
        capture_output=True,
    )


@pytest.fixture
def store(tmp_path: Path) -> Path:
    return tmp_path / "data" / "store.db"


@pytest.fixture
def backup(store: Path) -> bytes:
    """A decrypted backup with 12,40 spent, of a store that has 20,00 more since."""
    store.parent.mkdir()
    with _service(store) as api:
        _spend(api, 1240)
        content = Store(store).snapshot()
        _spend(api, 2000)
    return content


def test_a_restored_backup_is_the_store_and_the_one_it_replaced_is_kept(
    store: Path, backup: bytes
) -> None:
    done = _restore(backup, store)

    assert (done.returncode, done.stderr) == (0, b"")
    assert _spent(store) == 1240
    [kept] = store.parent.glob("replaced-*")
    assert str(kept) in done.stdout.decode()
    assert {p.name for p in store.parent.iterdir()} == {store.name, kept.name}
    assert _spent(kept / store.name) == 3240


def test_a_backup_is_restored_where_there_is_no_store(
    store: Path, backup: bytes
) -> None:
    store.unlink()
    journal = store.with_name("store.db-journal")
    journal.write_bytes(b"left behind")

    assert _restore(backup, store).returncode == 0

    assert _spent(store) == 1240
    assert not journal.exists()


def _kill_while_writing(store: Path) -> None:
    """Leaves the store as a service killed in the middle of a write does: the file half
    written, and beside it the journal that undoes it."""
    journal = store.with_name(f"{store.name}-journal")
    with closing(sqlite3.connect(store, isolation_level=None)) as writer:
        writer.execute("PRAGMA cache_size = 1")  # it writes before the commit
        writer.execute("BEGIN")
        writer.execute("CREATE TABLE half AS SELECT randomblob(200000) AS written")
        writer.execute("UPDATE split SET amount_cents = 1")
        writer.execute("CREATE TABLE more AS SELECT randomblob(200000) AS written")
        half = store.read_bytes(), journal.read_bytes()
        writer.execute("ROLLBACK")
    store.write_bytes(half[0])
    journal.write_bytes(half[1])


def test_the_store_of_a_killed_service_is_kept_whole(
    store: Path, backup: bytes
) -> None:
    _kill_while_writing(store)

    assert _restore(backup, store).returncode == 0

    assert _spent(store) == 1240
    [kept] = store.parent.glob("replaced-*")
    assert _spent(kept / store.name) == 3240


def test_a_restore_cut_before_its_last_step_leaves_the_store_in_its_place(
    store: Path, backup: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    def cut(*_: object) -> None:
        raise OSError("cut")

    _kill_while_writing(store)
    with monkeypatch.context() as patched:
        patched.setattr(Path, "replace", cut)
        with pytest.raises(OSError, match="cut"):
            replace_store(backup, store, NOW)

    assert _spent(store) == 3240


def test_a_store_being_written_is_not_replaced(store: Path, backup: bytes) -> None:
    live = store.read_bytes()
    with closing(sqlite3.connect(store, isolation_level=None)) as service:
        service.execute("BEGIN IMMEDIATE")
        done = _restore(backup, store)
    assert done.returncode == 1
    assert b"stop the service first" in done.stderr
    assert [p.name for p in store.parent.iterdir()] == [store.name]
    assert store.read_bytes() == live


def test_a_store_behind_a_link_is_the_one_replaced_and_kept(
    store: Path, backup: bytes, tmp_path: Path
) -> None:
    link = tmp_path / "link.db"
    link.symlink_to(store.relative_to(tmp_path))

    assert _restore(backup, link).returncode == 0

    assert link.is_symlink()
    assert _spent(store) == 1240
    [kept] = store.parent.glob("replaced-*")
    assert _spent(kept / store.name) == 3240


def test_a_store_that_cannot_be_held_is_not_replaced(
    store: Path, backup: bytes
) -> None:
    # A journal that cannot be opened: SQLite cannot tell what it would undo.
    store.with_name("store.db-journal").mkdir()
    live = store.read_bytes()

    assert _restore(backup, store).returncode == 1

    assert not list(store.parent.glob("replaced-*"))
    assert store.read_bytes() == live


def test_a_damaged_store_is_replaced_and_kept(store: Path, backup: bytes) -> None:
    store.write_bytes(b"damaged" * 1000)

    assert _restore(backup, store).returncode == 0

    assert _spent(store) == 1240
    [kept] = store.parent.glob("replaced-*")
    assert (kept / store.name).read_bytes() == b"damaged" * 1000


def test_a_file_that_is_not_a_whole_store_changes_nothing(
    store: Path, backup: bytes
) -> None:
    live = store.read_bytes()
    with closing(sqlite3.connect(":memory:")) as other:
        # Another program's, with the store's own version by chance.
        other.executescript(
            f"CREATE TABLE a (b); PRAGMA user_version = {SCHEMA_VERSION}"
        )
        another = other.serialize()
    for content in (
        another,
        b"",
        backup[:-1],
        backup[:-10],
        backup[:-4096],
        backup[:5000],
        b"not a store" * 1000,
    ):
        done = _restore(content, store)
        assert (done.returncode, done.stdout) == (1, b"")
        [sentence] = done.stderr.decode().splitlines()
        assert sentence.startswith("The backup was not restored: ")
        assert [p.name for p in store.parent.iterdir()] == [store.name]
        assert store.read_bytes() == live
