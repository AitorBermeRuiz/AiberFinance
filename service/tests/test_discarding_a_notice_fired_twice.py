"""The iOS Shortcut sometimes fires the same notice twice: the second, within a minute
of the first, is discarded. Made-up notices in the real shape; the clock is replaced."""

from datetime import datetime

from conftest import (
    BIZUM_RECEIVED,
    CAPTURE_TOKEN,
    CARD_PURCHASE,
    NOW,
    TRANSFER_RECEIVED,
    Clock,
)
from fastapi.testclient import TestClient
from test_joining_a_notice_with_a_created_side import sent_from_caixabank


def capture(api: TestClient, raw_text: str) -> str:
    answer = api.post(
        "/api/capture/notices",
        json={"source": "openbank", "raw_text": raw_text},
        headers={"X-Api-Token": CAPTURE_TOKEN},
    )
    status: str = answer.json()["status"]
    return status


def test_the_same_notice_within_a_minute_is_a_duplicate_and_stores_nothing(
    api: TestClient, clock: Clock
) -> None:
    assert capture(api, CARD_PURCHASE) == "created"
    clock.wait(59)

    assert capture(api, CARD_PURCHASE) == "duplicate"
    assert api.get("/api/inbox").json()["count"] == 1


def test_the_same_notice_a_minute_later_is_a_second_movement(
    api: TestClient, clock: Clock
) -> None:
    assert capture(api, CARD_PURCHASE) == "created"
    clock.wait(60)

    assert capture(api, CARD_PURCHASE) == "created"
    assert api.get("/api/inbox").json()["count"] == 2


def test_a_notice_without_a_time_fired_twice_across_a_minute_is_a_duplicate(
    api: TestClient, clock: Clock
) -> None:
    # It reads its time from when it arrived: 13:00:58 and 13:01:03 read differently.
    clock.now = datetime(2026, 11, 5, 13, 0, 58, tzinfo=NOW.tzinfo)
    assert capture(api, BIZUM_RECEIVED) == "created"
    clock.wait(5)

    assert capture(api, BIZUM_RECEIVED) == "duplicate"
    assert api.get("/api/inbox").json()["count"] == 1


def test_a_notice_that_reads_differently_within_the_minute_is_another_movement(
    api: TestClient, clock: Clock
) -> None:
    assert capture(api, CARD_PURCHASE) == "created"
    clock.wait(10)

    assert capture(api, CARD_PURCHASE.replace("12,40", "12,41")) == "created"


def test_a_transfer_notice_fired_twice_after_joining_its_created_side_is_a_duplicate(
    api: TestClient, clock: Clock
) -> None:
    sent_from_caixabank(api, 26000)
    assert capture(api, TRANSFER_RECEIVED) == "created"  # joined the created side
    clock.wait(5)

    assert capture(api, TRANSFER_RECEIVED) == "duplicate"
    assert api.get("/api/inbox").json()["count"] == 1


def test_a_leap_day_notice_is_not_lost_to_the_duplicate_check(api: TestClient) -> None:
    answer = api.post(
        "/api/capture/notices",
        json={
            "source": "openbank",
            "raw_text": CARD_PURCHASE.replace("03/11 13:45", "29/02 18:18"),
            "received_at": "2028-02-29T18:20:00+01:00",
        },
        headers={"X-Api-Token": CAPTURE_TOKEN},
    )

    assert answer.json()["status"] == "created"
