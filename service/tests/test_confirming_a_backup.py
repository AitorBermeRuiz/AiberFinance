"""The workflow engine confirms each backup it took outside, by the digest of its file.
Two days without one is the card «Copia sin hacer» of the Inbox."""

import hashlib
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx2
import pytest
from conftest import NOW, Clock, demo_app
from fastapi.testclient import TestClient
from pyrage import x25519  # type: ignore[import-untyped]

from aiberfinance.backups.backups import Backups
from aiberfinance.shared.clock import MADRID
from aiberfinance.store import Store

NO_BACKUP = "Ninguna copia de la carpeta tiene esa huella."


@pytest.fixture
def backups(store_path: Path, tmp_path: Path) -> Backups:
    key = str(x25519.Identity.generate().to_public())
    return Backups(Store(store_path), tmp_path / "backups", key)


@pytest.fixture
def service(store_path: Path, backups: Backups, clock: Clock) -> Iterator[TestClient]:
    """The service, its backups turned on for the first time on 5 November at 13:00."""
    with TestClient(demo_app(store_path, clock=clock, backups=backups)) as client:
        yield client


def digest(backup: Path) -> str:
    return hashlib.sha256(backup.read_bytes()).hexdigest()


def confirm(service: TestClient, sha256: str) -> httpx2.Response:
    """As the workflow engine does: over the container network, without the token."""
    return service.post("/api/backups/confirm", json={"sha256": sha256})


def not_done(service: TestClient) -> Any:
    """The card, which must count in the Inbox's number."""
    body = service.get("/api/inbox").json()
    cards = [body[c] for c in ("backup_not_done", "backup_test_due") if body[c]]
    assert body["count"] == len(body["movements"]) + len(cards)
    return body["backup_not_done"]


def test_two_days_without_a_confirmed_backup_is_a_card_the_next_one_removes(
    service: TestClient, backups: Backups, clock: Clock
) -> None:
    clock.now = datetime(2026, 11, 6, 3, 0, tzinfo=MADRID)
    first = backups.take(clock.now)
    clock.wait(300)
    answer = confirm(service, digest(first))
    assert (answer.status_code, answer.json()) == (200, {"backup": first.name})

    clock.now = datetime(2026, 11, 8, 2, 59, tzinfo=MADRID)
    assert not_done(service) is None
    clock.now = datetime(2026, 11, 8, 3, 0, tzinfo=MADRID)
    assert not_done(service) == {"last": "2026-11-06"}

    confirm(service, digest(backups.take(clock.now)))
    assert not_done(service) is None


def test_with_none_ever_confirmed_the_two_days_count_from_when_they_were_turned_on(
    service: TestClient, store_path: Path, backups: Backups, clock: Clock
) -> None:
    clock.now = NOW + timedelta(days=2, minutes=-1)
    assert not_done(service) is None
    # A restart is not a new beginning.
    with TestClient(demo_app(store_path, clock=clock, backups=backups)) as again:
        clock.wait(60)
        assert not_done(again) == {"last": None}


def test_a_digest_of_no_backup_in_the_folder_confirms_nothing(
    service: TestClient, backups: Backups, tmp_path: Path, clock: Clock
) -> None:
    folder = tmp_path / "backups"
    gone = backups.take(clock.now)
    gone_digest = digest(gone)
    gone.unlink()
    # Files and a folder that are not backups, whatever they are called.
    for name in (".aiberfinance-1.partial", "notes.txt", "aiberfinance-old.db.age"):
        (folder / name).write_bytes(b"other")
    (folder / "aiberfinance-20261101T020000Z.db.age").mkdir()
    clock.now += timedelta(days=2)

    for sha256 in ("0" * 64, gone_digest, hashlib.sha256(b"other").hexdigest()):
        answer = confirm(service, sha256)
        assert (answer.status_code, answer.json()) == (409, {"detail": NO_BACKUP})
    assert not_done(service) == {"last": None}
    assert confirm(service, "not a digest").status_code == 422


def test_confirming_an_old_backup_again_does_not_hide_that_there_are_no_new_ones(
    service: TestClient, backups: Backups, clock: Clock
) -> None:
    old = backups.take(clock.now)
    new = backups.take(clock.now + timedelta(days=1))
    clock.now += timedelta(days=1)
    confirm(service, digest(new))
    clock.now += timedelta(days=2)

    for backup in (old, new):
        assert confirm(service, digest(backup)).status_code == 200
        assert not_done(service) == {"last": "2026-11-06"}


def test_a_backup_dated_by_a_clock_that_was_ahead_confirms_nothing(
    service: TestClient, backups: Backups, clock: Clock
) -> None:
    misdated = backups.take(datetime(2030, 1, 1, 3, 0, tzinfo=MADRID))

    answer = confirm(service, digest(misdated))
    assert answer.status_code == 409
    assert "fecha futura" in answer.json()["detail"]


def test_a_file_that_cannot_be_read_does_not_stop_the_good_ones(
    service: TestClient,
    backups: Backups,
    tmp_path: Path,
    clock: Clock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    good = backups.take(clock.now)
    # A link to itself: unlike a file without permissions, root cannot read it either.
    broken = tmp_path / "backups" / "aiberfinance-20261101T020000Z.db.age"
    broken.symlink_to(broken)

    assert confirm(service, "0" * 64).status_code == 409
    assert f"{broken.name} could not be read" in caplog.text
    assert confirm(service, digest(good)).status_code == 200


def test_a_clock_that_was_ahead_when_one_was_confirmed_does_not_hide_the_card(
    service: TestClient, backups: Backups, clock: Clock
) -> None:
    clock.now = datetime(2030, 1, 1, 3, 0, tzinfo=MADRID)
    confirm(service, digest(backups.take(clock.now)))
    clock.now = NOW + timedelta(days=3)
    assert not_done(service) == {"last": None}

    confirm(service, digest(backups.take(clock.now)))
    assert not_done(service) is None
    clock.now += timedelta(days=2)
    assert not_done(service) == {"last": "2026-11-08"}


def test_a_service_that_lost_its_backup_key_still_says_the_backup_is_not_done(
    service: TestClient, store_path: Path, clock: Clock
) -> None:
    clock.now += timedelta(days=2)
    with TestClient(demo_app(store_path, clock=clock)) as without_backups:
        assert not_done(without_backups) == {"last": None}
        answer = confirm(without_backups, "0" * 64)
        assert answer.status_code == 409
        assert "apagadas" in answer.json()["detail"]


def test_a_service_that_never_had_backups_asks_for_none(
    api: TestClient, clock: Clock
) -> None:
    clock.now += timedelta(days=400)
    body = api.get("/api/inbox").json()
    assert (body["backup_not_done"], body["backup_test_due"]) == (None, None)


def test_a_confirmation_is_not_one_of_the_owners_changes(
    service: TestClient, backups: Backups, clock: Clock
) -> None:
    confirm(service, digest(backups.take(clock.now)))
    assert service.get("/api/changes").json() == {"changes": []}
