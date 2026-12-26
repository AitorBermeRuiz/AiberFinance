"""On the last day of the month, at 18:00, each device is told once what is left over."""

import time
from datetime import datetime
from pathlib import Path

from conftest import (
    CAPTURE_TOKEN,
    CARD_PURCHASE,
    Clock,
    FakePush,
    add,
    device,
)
from fastapi.testclient import TestClient

from aiberfinance.api import create_app
from aiberfinance.reminders.port import SurplusReminder
from aiberfinance.shared.clock import MADRID

IPHONE = device("iphone")["endpoint"]
MAC = device("mac")["endpoint"]
BUDGET = 123340  # the nine caps of the demo's start-up data


def at(clock: Clock, *moment: int) -> None:
    """Moves the clock and gives the service time to do what it should not."""
    year, month, day, hour, minute = (*moment, 0)[:5]
    clock.now = datetime(year, month, day, hour, minute, tzinfo=MADRID)
    time.sleep(0.1)  # some twenty looks at the clock


def reminded_of(push: FakePush, total: int) -> list[tuple[str, SurplusReminder]]:
    """The surplus reminders sent, once they are at least so many."""
    deadline = time.monotonic() + 10
    while len(push.surpluses) < total:
        assert time.monotonic() < deadline, f"only {push.surpluses} went out"
        time.sleep(0.005)
    return push.surpluses


def purchase(api: TestClient, amount: str) -> None:
    answer = api.post(
        "/api/capture/notices",
        json={
            "source": "openbank",
            "raw_text": CARD_PURCHASE.replace("12,40", amount),
        },
        headers={"X-Api-Token": CAPTURE_TOKEN},
    )
    assert answer.status_code == 200, answer.text


def test_the_last_day_at_eighteen_each_device_gets_the_month_and_what_is_left_over(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    purchase(service, "12,40")
    add(service, amount_cents=3500, day=28)
    add(service, match_text="ALQUILER", category="Piso", amount_cents=60000, day=29)

    at(clock, 2026, 11, 29, 18)
    at(clock, 2026, 11, 30, 17, 59)
    assert push.surpluses == []

    at(clock, 2026, 11, 30, 18)
    reminder = SurplusReminder(
        month="2026-11",
        surplus_cents=BUDGET - 1240 - 3500,
        expected_cents=3500,
        expected=("Gimnasio",),  # and not the flat's
        statements_missing=True,
    )
    assert reminded_of(push, 2) == [(IPHONE, reminder), (MAC, reminder)]
    budget = service.get("/api/budget", params={"month": "2026-11"}).json()
    assert budget["personal"]["surplus_cents"] == reminder.surplus_cents


def test_a_payment_that_counts_in_no_total_is_not_named(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    new = {
        "name": "Depósitos",
        "kind": "expense",
        "description": "Pasa por el banco.",
        "counts_in_totals": False,
    }
    assert service.post("/api/categories", json=new).is_success
    add(service, match_text="FONDO EJEMPLO", category="Depósitos", day=28)

    at(clock, 2026, 11, 30, 18)

    reminder = reminded_of(push, 2)[0][1]
    assert (reminder.expected_cents, reminder.expected) == (0, ())


def test_a_month_is_never_reminded_twice_also_across_a_restart(
    service: TestClient, push: FakePush, clock: Clock, store_path: Path
) -> None:
    at(clock, 2026, 11, 30, 18)
    reminded_of(push, 2)
    # The clock is put back over the hour, and the service starts again.
    at(clock, 2026, 11, 30, 17, 50)
    with TestClient(
        create_app(
            store_path,
            capture_token=CAPTURE_TOKEN,
            now=lambda: clock.now,
            push=push,
            look_every=0.005,
        )
    ):
        at(clock, 2026, 11, 30, 18, 1)
        assert len(push.surpluses) == 2

        # The next month has its own, from whichever of the two services is first.
        at(clock, 2026, 12, 31, 18)
        assert [r.month for _, r in reminded_of(push, 4)[2:]] == ["2026-12"] * 2
        time.sleep(0.1)
        assert len(push.surpluses) == 4


def test_an_hour_missed_the_day_before_does_not_bring_it_forward(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    # As when the machine was suspended from before 18:00 on the 29th.
    at(clock, 2026, 11, 29, 17)
    at(clock, 2026, 11, 30, 10)
    assert push.surpluses == []
    at(clock, 2026, 11, 30, 18)
    reminded_of(push, 2)


def test_with_nothing_left_over_nothing_is_sent(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    purchase(service, "1233,40")  # the whole budget
    at(clock, 2026, 11, 30, 18)
    assert push.surpluses == []


def test_a_device_that_fails_takes_the_reminder_from_no_other(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    push.failing = {IPHONE}
    at(clock, 2026, 11, 30, 18)
    assert [endpoint for endpoint, _ in reminded_of(push, 2)] == [IPHONE, MAC]
