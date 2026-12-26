"""The upload that settles a month says its surplus when it is not what the reminder said."""

import time
from datetime import date
from typing import Any

import pytest
from caixabank_files import caixabank_account_file
from conftest import Clock, FakePush, openbank_account_file, upload
from fastapi.testclient import TestClient
from openbank_card_files import openbank_card_file
from test_reminding_of_the_months_surplus import (
    BUDGET,
    IPHONE,
    MAC,
    at,
    purchase,
    reminded_of,
)


def files(downloaded: str) -> list[tuple[str, bytes]]:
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


def upload_all(api: TestClient, downloaded: str) -> list[dict[str, Any]]:
    answered = upload(api, *files(downloaded)).json()["files"]
    assert [a["outcome"] for a in answered] == ["imported"] * 3, answered
    return list(answered)


def settle_november(api: TestClient, clock: Clock) -> list[dict[str, Any]]:
    at(clock, 2026, 12, 6, 10)
    answered = upload_all(api, "06/12/2026")
    budget = api.get("/api/budget", params={"month": "2026-11"}).json()
    assert budget["personal"]["squared"] is True
    return answered


def test_one_that_reached_no_device_is_not_remembered(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    push.failing = {IPHONE, MAC}
    at(clock, 2026, 11, 30, 18)
    reminded_of(push, 2)
    time.sleep(0.1)

    purchase(service, "12,40")
    assert settle_november(service, clock)[-1]["firm_surpluses"] == []


def test_with_every_statement_up_to_the_day_none_is_missing(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    at(clock, 2026, 11, 30, 10)
    upload_all(service, "30/11/2026")
    at(clock, 2026, 11, 30, 18)
    assert [r.statements_missing for _, r in reminded_of(push, 2)] == [False, False]


def test_the_upload_that_settles_the_month_says_the_firm_surplus(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    purchase(service, "12,40")
    at(clock, 2026, 11, 30, 18)
    reminded_of(push, 2)

    answered = settle_november(service, clock)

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
    again = upload_all(service, "06/12/2026")
    assert [a["firm_surpluses"] for a in again] == [[], [], []]


@pytest.mark.parametrize("reminded", [True, False])
def test_a_firm_surplus_as_it_was_reminded_or_never_reminded_is_not_said(
    service: TestClient, push: FakePush, clock: Clock, reminded: bool
) -> None:
    at(clock, 2026, 11, 30, 10)
    upload_all(service, "30/11/2026")
    if reminded:
        at(clock, 2026, 11, 30, 18)
        reminded_of(push, 2)
    else:
        at(clock, 2026, 12, 1, 10)

    answered = settle_november(service, clock)

    assert [a["firm_surpluses"] for a in answered] == [[], [], []]


def test_the_first_file_of_an_account_settles_months_long_before_its_lines(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    at(clock, 2026, 11, 30, 18)
    reminded_of(push, 2)
    at(clock, 2027, 2, 10, 10)
    cuenta, tarjeta, _ = files("10/02/2027")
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


def test_the_file_that_fills_a_gap_settles_the_month_the_gap_began_in(
    service: TestClient, push: FakePush, clock: Clock
) -> None:
    at(clock, 2026, 11, 30, 18)
    reminded_of(push, 2)
    at(clock, 2027, 1, 10, 10)
    cuenta, tarjeta, _ = files("10/01/2027")
    november = (date(2026, 11, 9), "TIENDA EJEMPLO", "", -20.0, 780.0)
    december = (date(2026, 12, 10), "TIENDA EJEMPLO", "", -30.0, 750.0)
    january = (date(2027, 1, 7), "TIENDA EJEMPLO", "", -10.0, 740.0)
    with_a_gap = caixabank_account_file(january, november)
    upload(service, cuenta, tarjeta, ("caixabank.xls", with_a_gap))

    answered = upload(service, ("falta.xls", caixabank_account_file(december))).json()

    assert answered["files"][0]["firm_surpluses"] == [
        {
            "month": "2026-11",
            "surplus_cents": BUDGET - 1240 - 735 - 2000,
            "reminded_cents": BUDGET,
        }
    ]
