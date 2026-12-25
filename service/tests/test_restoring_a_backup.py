import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import CAPTURE_TOKEN, DEMO_STARTUP_DATA, NOW
from fastapi.testclient import TestClient

from aiberfinance.api import create_app
from aiberfinance.backups.restore import restore
from aiberfinance.store import Store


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
    # A journal of the old store, which SQLite would write over the restored one.
    journal = store.with_name("store.db-journal")
    journal.write_bytes(b"left behind")

    done = _restore(backup, store)

    assert (done.returncode, done.stderr) == (0, b"")
    assert _spent(store) == 1240
    [kept] = store.parent.glob("replaced-*")
    assert str(kept) in done.stdout.decode()
    assert {p.name for p in store.parent.iterdir()} == {store.name, kept.name}
    assert (kept / journal.name).read_bytes() == b"left behind"
    (kept / journal.name).unlink()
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


def test_a_restore_cut_before_its_last_step_leaves_the_store_in_its_place(
    store: Path, backup: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    def cut(*_: object) -> None:
        raise OSError("cut")

    with monkeypatch.context() as patched:
        patched.setattr(Path, "replace", cut)
        with pytest.raises(OSError, match="cut"):
            restore(backup, store, NOW)

    assert _spent(store) == 3240


def test_a_file_that_is_not_a_whole_store_changes_nothing(
    store: Path, backup: bytes
) -> None:
    live = store.read_bytes()
    for content in (b"", backup[:-4096], backup[:5000], b"not a store" * 1000):
        done = _restore(content, store)
        assert (done.returncode, done.stdout) == (1, b"")
        [sentence] = done.stderr.decode().splitlines()
        assert sentence.startswith("The backup was not restored: ")
        assert [p.name for p in store.parent.iterdir()] == [store.name]
        assert store.read_bytes() == live
