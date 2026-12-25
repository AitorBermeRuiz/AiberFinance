"""On the last day of the month, at 18:00, each device is told once what is left over; the
upload that settles the month says it again when it turned out to be another figure."""

import time
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest
from caixabank_files import caixabank_account_file
from conftest import (
    CAPTURE_TOKEN,
    CARD_PURCHASE,
    Clock,
    FakePush,
    add,
    device,
    openbank_account_file,
    upload,
)
from fastapi.testclient import TestClient
from openbank_card_files import openbank_card_file

from aiberfinance.api import create_app
from aiberfinance.reminders.port import SurplusReminder
from aiberfinance.shared.clock import MADRID

IPHONE = device("iphone")["endpoint"]
MAC = device("mac")["endpoint"]
BUDGET = 123340  # the nine caps of the demo's start-up data


def _at(clock: Clock, *moment: int) -> None:
    """Moves the clock and gives the service time to do what it should not."""
    year, month, day, hour, minute = (*moment, 0)[:5]
    clock.now = datetime(year, month, day, hour, minute, tzinfo=MADRID)
    time.sleep(0.1)  # some twenty looks at the clock


def _reminded(push: FakePush, total: int) -> list[tuple[str, SurplusReminder]]:
    """The surplus reminders sent, once they are at least so many."""
    deadline = time.monotonic() + 10
    while len(push.surpluses) < total:
        assert time.monotonic() < deadline, f"only {push.surpluses} went out"
        time.sleep(0.005)
    return push.surpluses


def _purchase(api: TestClient, amount: str) -> None:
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
    _purchase(service, "12,40")
    add(service, amount_cents=3500, day=28)
    add(service, match_text="ALQUILER", category="Piso", amount_cents=60000, day=29)

    _at(clock, 2026, 11, 29, 18)
    _at(clock, 2026, 11, 30, 17, 59)
    assert push.surpluses == []

    _at(clock, 2026, 11, 30, 18)
    reminder = SurplusReminder(
        month="2026-11",
        surplus_cents=BUDGET - 1240 - 3500,
        expected_cents=3500,
        expected=("Gimnasio",),  # and not the flat's
        statements_missing=True,
    )
    assert _reminded(push, 2) == [(IPHONE, reminder), (MAC, reminder)]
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

    _at(clock, 2026, 11, 30, 18)

    reminder = _reminded(push, 2)[0][1]
    assert (reminder.expected_cents, reminder.expected) == (0, ())


def test_a_month_is_never_reminded_twice_also_across_a_restart(
    service: TestClient, push: FakePush, clock: Clock, store_path: Path
) -> None:
    _at(clock, 2026, 11, 30, 18)
    _reminded(push, 2)
    # The clock is put back over the hour, and the service starts again.
    _at(clock, 2026, 11, 30, 17, 50)
    with TestClient(
        create_app(
            store_path,
            capture_token=CAPTURE_TOKEN,
            now=lambda: clock.now,
            push=push,
            look_every=0.005,
        )
    ):
        _at(clock, 2026, 11, 30, 18, 1)
        assert len(push.surpluses) == 2

        # The next month has its own, from whichever of the two services is first.
        _at(clock, 2026, 12, 31, 18)
        assert [r.month for _, r in _reminded(push, 4)[2:]] == ["2026-12"] * 2
        time.sleep(0.1)
        assert len(push.surpluses) == 4


def test_a_hour_missed_the_day_before_does_not_bring_it_forward(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    # As when the machine was suspended from before 18:00 on the 29th.
    _at(clock, 2026, 11, 29, 17)
    _at(clock, 2026, 11, 30, 10)
    assert push.surpluses == []
    _at(clock, 2026, 11, 30, 18)
    _reminded(push, 2)


def test_with_nothing_left_over_nothing_is_sent(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    _purchase(service, "1233,40")  # the whole budget
    _at(clock, 2026, 11, 30, 18)
    assert push.surpluses == []


def test_one_that_reached_no_device_is_not_remembered(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    push.failing = {IPHONE, MAC}
    _at(clock, 2026, 11, 30, 18)
    _reminded(push, 2)
    time.sleep(0.1)

    _purchase(service, "12,40")
    assert _settle_november(service, clock)[-1]["firm_surpluses"] == []


def test_a_device_that_fails_takes_the_reminder_from_no_other(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    push.failing = {IPHONE}
    _at(clock, 2026, 11, 30, 18)
    assert [endpoint for endpoint, _ in _reminded(push, 2)] == [IPHONE, MAC]


def test_with_every_statement_up_to_the_day_none_is_missing(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    _at(clock, 2026, 11, 30, 10)
    _upload_all(service, "30/11/2026")
    _at(clock, 2026, 11, 30, 18)
    assert [r.statements_missing for _, r in _reminded(push, 2)] == [False, False]


def _files(downloaded: str) -> list[tuple[str, bytes]]:
    """Every bank account's and the credit card's file, downloaded that day: a purchase of
    12,40 on the 3rd, and a charge of 20,00 of the second bank, which sends no notice."""
    return [
        (
            "cuenta.xls",
            openbank_account_file(
                (
                    "04/11/2026",
                    "03/11/2026",
                    "COMPRA EN SUPERMERCADO EJEMPLO, CON LA TARJETA : 4000123456780000 "
                    "EL 2026-11-03",
                    "-12,40",
                    "1.487,60",
                ),
                downloaded=f"{downloaded} 9:30h",
            ),
        ),
        (
            "tarjeta.xls",
            openbank_card_file(
                ("04-11-2026", "00:00", "FARMACIA EJEMPLO", "-7,35"),
                total="-7,35",
                available="372,65",
                downloaded=f"{downloaded} 09:30h",
            ),
        ),
        (
            "caixabank.xls",
            caixabank_account_file(
                (date(2026, 11, 9), "TIENDA EJEMPLO", "", -20.0, 780.0)
            ),
        ),
    ]


def _upload_all(api: TestClient, downloaded: str) -> list[dict[str, Any]]:
    answered = upload(api, *_files(downloaded)).json()["files"]
    assert [a["outcome"] for a in answered] == ["imported"] * 3, answered
    return list(answered)


def _settle_november(api: TestClient, clock: Clock) -> list[dict[str, Any]]:
    _at(clock, 2026, 12, 6, 10)
    answered = _upload_all(api, "06/12/2026")
    budget = api.get("/api/budget", params={"month": "2026-11"}).json()
    assert budget["personal"]["squared"] is True
    return answered


def test_the_upload_that_settles_the_month_says_the_firm_surplus(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    _purchase(service, "12,40")
    _at(clock, 2026, 11, 30, 18)
    _reminded(push, 2)

    answered = _settle_november(service, clock)

    # Only the last file leaves nothing missing.
    assert [a["firm_surpluses"] for a in answered] == [
        [],
        [],
        [
            {
                "month": "2026-11",
                "surplus_cents": BUDGET - 1240 - 735 - 2000,
                "reminded_cents": BUDGET - 1240,
            }
        ],
    ]
    # Said once: the same files change nothing.
    again = _upload_all(service, "06/12/2026")
    assert [a["firm_surpluses"] for a in again] == [[], [], []]


@pytest.mark.parametrize("reminded", [True, False])
def test_a_firm_surplus_as_it_was_reminded_or_never_reminded_is_not_said(
    service: TestClient, push: FakePush, clock: Clock, reminded: bool
) -> None:
    _at(clock, 2026, 11, 30, 10)
    _upload_all(service, "30/11/2026")
    if reminded:
        _at(clock, 2026, 11, 30, 18)
        _reminded(push, 2)
    else:
        _at(clock, 2026, 12, 1, 10)

    answered = _settle_november(service, clock)

    assert [a["firm_surpluses"] for a in answered] == [[], [], []]


def test_the_first_file_of_an_account_settles_months_long_before_its_lines(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    _at(clock, 2026, 11, 30, 18)
    _reminded(push, 2)
    _at(clock, 2027, 2, 10, 10)
    cuenta, tarjeta, _ = _files("10/02/2027")
    caixabank = caixabank_account_file((date(2027, 2, 9), "TIENDA", "", -20.0, 780.0))

    answered = upload(service, cuenta, tarjeta, ("caixabank.xls", caixabank)).json()

    assert [a["firm_surpluses"] for a in answered["files"]] == [
        [],
        [],
        [
            {
                "month": "2026-11",
                "surplus_cents": BUDGET - 1240 - 735,
                "reminded_cents": BUDGET,
            }
        ],
    ]
