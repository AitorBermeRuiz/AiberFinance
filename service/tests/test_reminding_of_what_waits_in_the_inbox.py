import logging
import time
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import pytest
from conftest import (
    BIZUM_RECEIVED,
    CAPTURE_TOKEN,
    CARD_PURCHASE,
    DEMO_STARTUP_DATA,
    Clock,
    FakePush,
    device,
)
from fastapi.testclient import TestClient

from aiberfinance.api import create_app
from aiberfinance.shared.clock import MADRID
from aiberfinance.store import Store

IPHONE = device("iphone")["endpoint"]
MAC = device("mac")["endpoint"]


@pytest.fixture
def push() -> FakePush:
    return FakePush()


@pytest.fixture
def service(store_path: Path, push: FakePush, clock: Clock) -> Iterator[TestClient]:
    """The service with two devices registered, looking at the faked clock all the time."""
    with TestClient(
        create_app(
            store_path,
            capture_token=CAPTURE_TOKEN,
            startup_data=DEMO_STARTUP_DATA,
            now=lambda: clock.now,
            push=push,
            look_every=0.005,
        )
    ) as api:
        for name in ("iphone", "mac"):
            assert api.post("/api/reminders/devices", json=device(name)).is_success
        yield api


def _capture(api: TestClient, raw_text: str) -> None:
    answer = api.post(
        "/api/capture/notices",
        json={"source": "openbank", "raw_text": raw_text},
        headers={"X-Api-Token": CAPTURE_TOKEN},
    )
    assert answer.status_code == 200, answer.text


def _at(clock: Clock, day: int, hour: int, minute: int = 0) -> None:
    """Moves the clock and gives the service time to do what it should not."""
    clock.now = datetime(2026, 11, day, hour, minute, tzinfo=MADRID)
    time.sleep(0.1)  # some twenty looks at the clock


def _sent_by(push: FakePush, total: int) -> list[tuple[str, int]]:
    """What has been sent, once it is at least so many."""
    deadline = time.monotonic() + 10
    while len(push.sent) < total:
        assert time.monotonic() < deadline, f"only {push.sent} went out"
        time.sleep(0.005)
    return push.sent


def test_at_eight_and_at_eighteen_each_device_gets_one_reminder_with_the_number(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    _capture(service, CARD_PURCHASE)
    _at(clock, 5, 17, 59)
    assert push.sent == []

    _at(clock, 5, 18)
    _sent_by(push, 2)
    _at(clock, 5, 18, 30)
    assert push.sent == [(IPHONE, 1), (MAC, 1)]

    _capture(service, BIZUM_RECEIVED)
    _at(clock, 6, 7, 59)
    assert len(push.sent) == 2
    _at(clock, 6, 8)
    assert _sent_by(push, 4)[2:] == [(IPHONE, 2), (MAC, 2)]


def test_with_an_empty_inbox_nothing_is_sent(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    assert service.get("/api/inbox").json()["count"] == 0
    _at(clock, 5, 18)
    _at(clock, 6, 8)
    assert push.sent == []


def test_the_number_counts_the_cards_that_are_no_movement(
    service: TestClient, push: FakePush, clock: Clock, store_path: Path
) -> None:
    _capture(service, CARD_PURCHASE)
    # On for months with no backup confirmed nor tested: two cards.
    Store(store_path).remember_backups_on(datetime(2026, 5, 1, tzinfo=MADRID))
    inbox = service.get("/api/inbox").json()
    assert (inbox["count"], len(inbox["movements"])) == (3, 1)

    _at(clock, 5, 18)

    assert _sent_by(push, 2) == [(IPHONE, 3), (MAC, 3)]


def test_an_expired_device_is_removed_and_the_others_get_their_reminder(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    _capture(service, CARD_PURCHASE)
    push.expired = {IPHONE}

    _at(clock, 5, 18)
    _sent_by(push, 2)
    _at(clock, 6, 8)

    assert _sent_by(push, 3) == [(IPHONE, 1), (MAC, 1), (MAC, 1)]
    assert len(service.get("/api/reminders").json()["devices"]) == 1


def test_a_device_that_fails_once_stays_and_the_log_does_not_name_it(
    service: TestClient,
    push: FakePush,
    clock: Clock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _capture(service, CARD_PURCHASE)
    push.failing = {IPHONE}

    with caplog.at_level(logging.INFO):
        _at(clock, 5, 18)
        _sent_by(push, 2)
    push.failing = set()
    _at(clock, 6, 8)

    assert _sent_by(push, 4) == [(IPHONE, 1), (MAC, 1)] * 2
    assert "A reminder did not go out" in caplog.text
    assert IPHONE not in caplog.text


def test_an_unregistered_device_gets_no_more(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    _capture(service, CARD_PURCHASE)
    iphone, _ = service.get("/api/reminders").json()["devices"]
    service.delete(f"/api/reminders/devices/{iphone}")
    _at(clock, 5, 18)
    assert _sent_by(push, 1) == [(MAC, 1)]
