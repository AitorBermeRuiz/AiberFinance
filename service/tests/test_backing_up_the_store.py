import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from contextlib import closing
from datetime import datetime
from pathlib import Path

import pytest
from conftest import BIZUM_RECEIVED, CAPTURE_TOKEN, CARD_PURCHASE, Clock
from fastapi.testclient import TestClient
from pyrage import decrypt, x25519  # type: ignore[import-untyped]

from aiberfinance.api import app_from_env, create_app
from aiberfinance.backups.backups import Backups
from aiberfinance.shared.clock import MADRID
from aiberfinance.store import Store

KEY = x25519.Identity.generate()
PUBLIC_KEY = str(KEY.to_public())
MONTHS = ("2026-10", "2026-11")


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    return tmp_path / "backups"


@pytest.fixture
def service(store_path: Path, folder: Path, clock: Clock) -> TestClient:
    """The service with its backups on, looking at the faked clock all the time."""
    return TestClient(
        create_app(
            store_path,
            capture_token=CAPTURE_TOKEN,
            startup_data=Path(__file__).parents[1] / "demo" / "startup.sql",
            now=lambda: clock.now,
            backups=Backups(Store(store_path), folder, PUBLIC_KEY),
            look_every=0.005,
        )
    )


def _in(folder: Path) -> list[Path]:
    return sorted(folder.iterdir()) if folder.exists() else []


def _finished(folder: Path) -> list[Path]:
    """The backups with their final name: one being written has another."""
    return sorted(folder.glob("*.age"))


def _wait_until(happened: Callable[[], object]) -> None:
    deadline = time.monotonic() + 10
    while not happened():
        assert time.monotonic() < deadline, "it never happened"
        time.sleep(0.005)


def _capture(api: TestClient, raw_text: str) -> None:
    answer = api.post(
        "/api/capture/notices",
        json={"source": "openbank", "raw_text": raw_text},
        headers={"X-Api-Token": CAPTURE_TOKEN},
    )
    assert answer.status_code == 200, answer.text


def _months(api: TestClient) -> list[object]:
    return [
        api.get(f"/api/{screen}", params={"month": month}).json()
        for screen in ("budget", "summary")
        for month in MONTHS
    ]


def _command(store_path: Path, folder: Path, key: str) -> "subprocess.Popen[str]":
    return subprocess.Popen(
        [sys.executable, "-m", "aiberfinance.backups"],
        env={
            "AIBERFINANCE_STORE": str(store_path),
            "AIBERFINANCE_BACKUP_FOLDER": str(folder),
            "AIBERFINANCE_BACKUP_PUBLIC_KEY": key,
        },
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )


def test_at_three_in_madrid_an_encrypted_backup_appears_once(
    service: TestClient, folder: Path, clock: Clock
) -> None:
    with service:
        clock.now = datetime(2026, 11, 6, 2, 59, 59, tzinfo=MADRID)
        time.sleep(0.1)  # some twenty looks at the clock
        assert _in(folder) == []

        clock.now = datetime(2026, 11, 6, 3, 0, tzinfo=MADRID)
        _wait_until(lambda: _finished(folder))
        clock.now = datetime(2026, 11, 6, 23, 0, tzinfo=MADRID)
        time.sleep(0.1)
        assert [b.name for b in _in(folder)] == ["aiberfinance-20261106T020000Z.db.age"]
        assert b"SQLite" not in _in(folder)[0].read_bytes()

        clock.now = datetime(2026, 11, 7, 3, 0, tzinfo=MADRID)
        _wait_until(lambda: len(_finished(folder)) == 2)


def test_a_decrypted_backup_is_the_store_with_its_month_totals(
    service: TestClient, folder: Path, clock: Clock, tmp_path: Path
) -> None:
    with service:
        _capture(service, CARD_PURCHASE)
        _capture(service, BIZUM_RECEIVED)
        clock.now = datetime(2026, 11, 6, 3, 0, tzinfo=MADRID)
        _wait_until(lambda: _finished(folder))
        live = _months(service)
        budget = service.get("/api/budget", params={"month": "2026-11"}).json()
        assert sum(c["spent_cents"] for c in budget["categories"]) == 1240

    restored = tmp_path / "restored.db"
    restored.write_bytes(decrypt(_in(folder)[0].read_bytes(), [KEY]))
    with TestClient(
        create_app(restored, capture_token=CAPTURE_TOKEN, now=lambda: clock.now)
    ) as api:
        assert _months(api) == live


def test_a_backup_holds_the_store_file_alone(
    service: TestClient, store_path: Path, folder: Path, clock: Clock
) -> None:
    with service:
        _capture(service, CARD_PURCHASE)
        clock.now = datetime(2026, 11, 6, 3, 0, tzinfo=MADRID)
        _wait_until(lambda: _finished(folder))

    content = decrypt(_in(folder)[0].read_bytes(), [KEY])
    with (
        closing(sqlite3.connect(":memory:")) as backup,
        closing(sqlite3.connect(store_path)) as live,
    ):
        backup.deserialize(content)
        assert list(backup.iterdump()) == list(live.iterdump())
    # Nothing around the SQLite file, and the service's secret is not in it.
    assert content[:16] == b"SQLite format 3\0"
    assert len(content) == store_path.stat().st_size
    assert CAPTURE_TOKEN.encode() not in content


def test_a_snapshot_that_fails_verification_is_logged_and_leaves_the_earlier_ones(
    service: TestClient,
    store_path: Path,
    folder: Path,
    clock: Clock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with service:
        clock.now = datetime(2026, 11, 6, 3, 0, tzinfo=MADRID)
        _wait_until(lambda: _finished(folder))
        earlier = _in(folder)
        with closing(sqlite3.connect(store_path)) as store, store:
            # A row its own table forbids, as a damaged file would hold.
            store.execute("PRAGMA ignore_check_constraints = ON")
            store.execute("UPDATE account SET kind = 'broken' WHERE id = 1")

        clock.now = datetime(2026, 11, 7, 3, 0, tzinfo=MADRID)
        _wait_until(lambda: "nightly backup failed" in caplog.text)

        assert "integrity check" in caplog.text
        assert _in(folder) == earlier
        assert service.get("/api/inbox").status_code == 200

        # The next night tries again.
        with closing(sqlite3.connect(store_path)) as store, store:
            store.execute("UPDATE account SET kind = 'bank' WHERE id = 1")
        clock.now = datetime(2026, 11, 8, 3, 0, tzinfo=MADRID)
        _wait_until(lambda: len(_finished(folder)) == 2)


def test_a_change_made_while_the_backup_is_taken_does_not_spoil_it(
    service: TestClient, store_path: Path, folder: Path, clock: Clock
) -> None:
    done = threading.Event()

    def keep_changing() -> None:
        with closing(sqlite3.connect(store_path, timeout=30)) as store:
            while not done.is_set():
                started = time.monotonic()
                with store:
                    store.execute("UPDATE split SET amount_cents = amount_cents + 1")
                # As long as the write took: on a slow disk a fixed rest leaves the store
                # locked nearly all the time, and the backup never gets its turn.
                time.sleep(time.monotonic() - started)

    with service:
        _capture(service, CARD_PURCHASE)
        writer = threading.Thread(target=keep_changing)
        writer.start()
        try:
            backups = Backups(Store(store_path), folder, PUBLIC_KEY)
            for _ in range(50):
                backups.take(clock.now)  # raises when the copy fails its checks
        finally:
            done.set()
            writer.join()


def test_a_clock_put_right_neither_stops_the_backups_nor_repeats_one(
    service: TestClient, folder: Path, clock: Clock
) -> None:
    with service:
        clock.now = datetime(2030, 1, 1, 3, 0, tzinfo=MADRID)  # a wrong clock
        _wait_until(lambda: len(_finished(folder)) == 1)
        clock.now = datetime(2026, 11, 6, 2, 0, tzinfo=MADRID)
        time.sleep(0.1)
        clock.now = datetime(2026, 11, 6, 3, 0, tzinfo=MADRID)
        _wait_until(lambda: len(_finished(folder)) == 2)

        clock.now = datetime(2026, 11, 6, 2, 59, 50, tzinfo=MADRID)
        time.sleep(0.1)
        clock.now = datetime(2026, 11, 6, 3, 0, 5, tzinfo=MADRID)
        time.sleep(0.1)
        assert len(_finished(folder)) == 2


def test_a_first_start_with_the_clock_ahead_does_not_silence_the_inbox(
    service: TestClient, folder: Path, clock: Clock
) -> None:
    clock.now = datetime(2030, 1, 1, 13, 0, tzinfo=MADRID)
    with service:
        clock.now = datetime(2026, 11, 6, 2, 0, tzinfo=MADRID)
        time.sleep(0.1)  # some twenty looks at the clock
        clock.now = datetime(2026, 11, 6, 3, 0, tzinfo=MADRID)
        _wait_until(lambda: _finished(folder))  # nobody confirms it
        # Before the next night, so that only this one can have put the date right.
        clock.now = datetime(2026, 11, 8, 2, 59, tzinfo=MADRID)
        _wait_until(lambda: len(_finished(folder)) == 2)
        clock.now = datetime(2026, 11, 8, 3, 0, tzinfo=MADRID)
        assert service.get("/api/inbox").json()["backup_not_done"] == {"last": None}


def test_backups_dated_by_a_clock_that_was_ahead_make_room_for_the_new_ones(
    service: TestClient, store_path: Path, folder: Path, clock: Clock
) -> None:
    with service:
        backups = Backups(Store(store_path), folder, PUBLIC_KEY)
        for day in range(1, 8):
            backups.take(datetime(2030, 1, day, 3, 0, tzinfo=MADRID))
        taken = [
            backups.take(datetime(2026, 11, day, 3, 0, tzinfo=MADRID))
            for day in range(6, 13)
        ]

    assert _in(folder) == taken


def test_a_clock_put_back_a_little_still_drops_the_oldest_backup(
    service: TestClient, store_path: Path, folder: Path
) -> None:
    with service:
        backups = Backups(Store(store_path), folder, PUBLIC_KEY)
        nights = [
            backups.take(datetime(2026, 11, day, 3, 0, tzinfo=MADRID))
            for day in range(1, 8)
        ]
        late = backups.take(datetime(2026, 11, 7, 2, 59, tzinfo=MADRID))

    assert _in(folder) == sorted([*nights[1:], late])


def test_an_old_backup_that_cannot_be_deleted_does_not_hide_the_new_one(
    service: TestClient,
    store_path: Path,
    folder: Path,
    clock: Clock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # A folder with a backup's name cannot be deleted like a file.
    for day in range(1, 8):
        (folder / f"aiberfinance-202610{day:02d}T020000Z.db.age").mkdir(parents=True)
    with service:
        backup = Backups(Store(store_path), folder, PUBLIC_KEY).take(clock.now)

    assert decrypt(backup.read_bytes(), [KEY])[:16] == b"SQLite format 3\0"
    assert "old backups could not be deleted" in caplog.text


def test_a_half_written_file_left_by_a_killed_service_goes_with_the_next_backup(
    service: TestClient, store_path: Path, folder: Path, clock: Clock
) -> None:
    folder.mkdir()
    left, being_written = (folder / f".aiberfinance-{n}.db.age.partial" for n in "12")
    for partial in (left, being_written):
        partial.touch()
    two_hours_ago = time.time() - 7200
    os.utime(left, (two_hours_ago, two_hours_ago))
    with service:
        backup = Backups(Store(store_path), folder, PUBLIC_KEY).take(clock.now)

    assert _in(folder) == sorted([being_written, backup])


def test_only_the_last_seven_backups_stay(
    service: TestClient, folder: Path, clock: Clock
) -> None:
    folder.mkdir()
    (folder / "notes.txt").write_text("not a backup", encoding="utf-8")
    with service:
        for day in range(6, 15):  # nine nights
            clock.now = datetime(2026, 11, day, 3, 0, tzinfo=MADRID)
            name = f"aiberfinance-202611{day:02d}T020000Z.db.age"
            _wait_until((folder / name).exists)
        _wait_until(lambda: len(_in(folder)) == 8)

    assert [b.name for b in _in(folder)] == [
        *(f"aiberfinance-202611{day:02d}T020000Z.db.age" for day in range(8, 15)),
        "notes.txt",
    ]


def test_one_command_takes_the_same_backup_while_the_service_runs(
    service: TestClient, store_path: Path, folder: Path
) -> None:
    with service:
        out, err = _command(store_path, folder, PUBLIC_KEY).communicate()

    [backup] = _in(folder)
    assert (out.strip(), err) == (str(backup), "")
    assert re.fullmatch(r"aiberfinance-\d{8}T\d{6}Z\.db\.age", backup.name)
    assert decrypt(backup.read_bytes(), [KEY])[:16] == b"SQLite format 3\0"


def test_the_command_says_why_no_backup_was_taken(tmp_path: Path, folder: Path) -> None:
    missing = tmp_path / "missing.db"
    empty = tmp_path / "empty.db"
    empty.touch()
    secret = str(KEY)
    runs = {
        "there is no store at": _command(missing, folder, PUBLIC_KEY),
        "schema version 0": _command(empty, folder, PUBLIC_KEY),
        "AIBERFINANCE_BACKUP_PUBLIC_KEY is not set": _command(empty, folder, ""),
        "is not a classic age public key": _command(empty, folder, secret),
    }
    for reason, run in runs.items():
        out, err = run.communicate()
        assert run.returncode == 1
        assert out == ""
        assert err.startswith("No backup was taken: ") and reason in err
        assert secret not in err
    assert not missing.exists()
    assert _in(folder) == []


def test_without_a_public_key_the_service_starts_and_says_backups_are_off(
    store_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setenv("AIBERFINANCE_STORE", str(store_path))
    monkeypatch.setenv("AIBERFINANCE_CAPTURE_TOKEN", CAPTURE_TOKEN)
    monkeypatch.delenv("AIBERFINANCE_BACKUP_PUBLIC_KEY", raising=False)

    with TestClient(app_from_env()) as api:
        assert api.get("/api/inbox").status_code == 200

    assert "Backups are off" in caplog.text
