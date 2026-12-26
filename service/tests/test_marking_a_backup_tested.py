"""Every three months the Inbox asks to test a backup, «Toca probar una copia», with a
button that marks it done and can be undone."""

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from conftest import Clock, demo_app
from fastapi.testclient import TestClient
from pyrage import x25519  # type: ignore[import-untyped]

from aiberfinance.backups.backups import Backups
from aiberfinance.shared.clock import MADRID
from aiberfinance.store import Store


@pytest.fixture
def service(store_path: Path, tmp_path: Path, clock: Clock) -> Iterator[TestClient]:
    """The service, its backups turned on for the first time on 30 November."""
    clock.now = datetime(2026, 11, 30, 13, 0, tzinfo=MADRID)
    key = str(x25519.Identity.generate().to_public())
    backups = Backups(Store(store_path), tmp_path / "backups", key)
    with TestClient(demo_app(store_path, clock=clock, backups=backups)) as client:
        yield client


def day(year: int, month: int, day: int) -> datetime:
    return datetime(year, month, day, 0, 0, tzinfo=MADRID)


def due(service: TestClient) -> Any:
    return service.get("/api/inbox").json()["backup_test_due"]


def test_three_months_after_the_last_test_the_inbox_asks_for_another(
    service: TestClient, clock: Clock
) -> None:
    # Before any test, since the backups were turned on; February has no 30th.
    clock.now = day(2027, 2, 27)
    assert due(service) is None
    clock.now = day(2027, 2, 28)
    count = service.get("/api/inbox").json()["count"]
    assert due(service) == {"last": None}

    answer = service.post("/api/backups/tested")

    assert answer.status_code == 200, answer.text
    assert answer.json()["summary"] == "Probada una copia."
    assert due(service) is None
    assert service.get("/api/inbox").json()["count"] == count - 1
    clock.now = day(2027, 5, 27)
    assert due(service) is None
    clock.now = day(2027, 5, 28)
    assert due(service) == {"last": "2027-02-28"}


def test_undoing_the_mark_brings_back_the_card_and_the_test_before(
    service: TestClient, clock: Clock
) -> None:
    clock.now = day(2027, 2, 28)
    service.post("/api/backups/tested")
    clock.now = day(2027, 6, 1)
    change = service.post("/api/backups/tested").json()["change_id"]
    assert due(service) is None

    assert service.post(f"/api/changes/{change}/undo").status_code == 200

    assert due(service) == {"last": "2027-02-28"}
    assert service.post("/api/backups/tested").status_code == 200


def test_a_second_tap_marks_nothing(service: TestClient, clock: Clock) -> None:
    clock.now = day(2027, 2, 28)
    service.post("/api/backups/tested")

    again = service.post("/api/backups/tested")

    assert again.status_code == 409
    assert again.json() == {"detail": "Todavía no toca probar una copia."}
    assert len(service.get("/api/changes").json()["changes"]) == 1


def test_a_test_marked_by_a_clock_that_was_ahead_does_not_hide_the_next_ones(
    service: TestClient, clock: Clock
) -> None:
    clock.now = day(2031, 1, 1)
    service.post("/api/backups/tested")
    clock.now = day(2027, 3, 1)
    assert due(service) == {"last": None}

    assert service.post("/api/backups/tested").status_code == 200
    assert due(service) is None
