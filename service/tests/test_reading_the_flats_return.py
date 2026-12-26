"""The Piso screen's return: twelve complete months of result over the capital. A month
counts once it has ended and begins on or after the day the data starts (the latest start
date among the bank accounts that hold the flat's movements)."""

from datetime import datetime
from pathlib import Path
from typing import Any

import test_measuring_the_flat_apart_from_the_month as flat_apart
from conftest import Clock
from fastapi.testclient import TestClient
from test_managing_expense_rules import add_rule
from test_marking_the_months_loaded_from_the_spreadsheet import load_total
from test_proposing_an_incoming_payment import Capture
from test_proposing_an_incoming_payment_by_a_rule import RENT, TENANT, bizum

api = flat_apart.api  # its fixture: the demo (accounts start 2026-11-01) with the flat

CAPITAL = 2341800


def flat_return(api: TestClient) -> dict[str, Any]:
    flat_id = api.get("/api/assets").json()["assets"][0]["id"]
    answer = api.get(f"/api/assets/{flat_id}/return")
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body


def write_capital(api: TestClient, cents: int) -> None:
    flat_id = api.get("/api/assets").json()["assets"][0]["id"]
    assert (
        api.patch(f"/api/assets/{flat_id}", json={"capital_cents": cents}).status_code
        == 200
    )


def collect(
    api: TestClient, capture: Capture, clock: Clock, months: list[tuple[int, int]]
) -> None:
    """The rent of each month, captured on its 5th: 343,56 in the first, 261,00 in the
    rest (3.214,56 over twelve)."""
    add_rule(api, TENANT, "Rentas", **RENT)
    for index, (year, month) in enumerate(months):
        clock.now = datetime(year, month, 5, 13, 0, tzinfo=clock.now.tzinfo)
        bizum(capture, "343,56" if index == 0 else "261,00")


def months_from(year: int, month: int, count: int) -> list[tuple[int, int]]:
    return [
        ((year * 12 + month - 1 + n) // 12, (month - 1 + n) % 12 + 1)
        for n in range(count)
    ]


def read_on(api: TestClient, clock: Clock, year: int, month: int) -> dict[str, Any]:
    clock.now = clock.now.replace(year=year, month=month, day=18)
    return flat_return(api)


def test_twelve_complete_months_over_the_capital_read_as_a_percentage(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    collect(api, capture, clock, months_from(2026, 12, 12))  # until 2027-11
    write_capital(api, CAPITAL)

    answer = read_on(api, clock, 2027, 12)

    assert answer["months"][0] == "2026-12" and answer["months"][-1] == "2027-11"
    assert answer["months_missing"] == 0
    assert answer["result_cents"] == 321456
    assert answer["capital_cents"] == CAPITAL
    assert answer["percent"] == 13.73


def test_the_month_in_progress_is_not_one_of_the_twelve(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    collect(api, capture, clock, months_from(2026, 12, 13))  # 2027-12 is in progress
    write_capital(api, CAPITAL)

    answer = read_on(api, clock, 2027, 12)

    assert answer["result_cents"] == 321456


def test_fewer_than_twelve_complete_months_say_how_many_are_missing_and_give_no_percentage(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    collect(api, capture, clock, months_from(2026, 11, 9))
    write_capital(api, CAPITAL)

    answer = read_on(api, clock, 2027, 8)  # the data starts 2026-11-01: 9 months ended

    assert answer["months_missing"] == 3
    assert answer["percent"] is None and answer["result_cents"] is None


def test_the_first_month_counts_when_the_data_starts_on_its_first_day(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    collect(api, capture, clock, months_from(2026, 11, 12))
    write_capital(api, CAPITAL)

    assert read_on(api, clock, 2027, 11)["months_missing"] == 0
    assert read_on(api, clock, 2027, 10)["months_missing"] == 1


def test_a_flat_movement_from_before_the_accounts_start_does_not_make_those_months_complete(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    collect(api, capture, clock, months_from(2026, 9, 12))  # two before 2026-11-01
    write_capital(api, CAPITAL)

    answer = read_on(api, clock, 2027, 9)  # the twelve are 2026-09 to 2027-08

    assert answer["months_missing"] == 2 and answer["percent"] is None


def test_a_later_account_that_holds_flat_movements_moves_the_data_start_to_its_own(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    collect(api, capture, clock, months_from(2026, 12, 12))
    api.post(
        "/api/accounts",
        json={"name": "Ahorro", "kind": "bank", "start_date": "2027-03-01"},
    )
    clock.now = clock.now.replace(year=2027, month=3, day=6)
    moved = bizum(capture, "10,00")
    api.put(f"/api/movements/{moved}/account", json={"account": "Ahorro"})
    write_capital(api, CAPITAL)

    answer = read_on(api, clock, 2027, 12)

    assert answer["months_missing"] == 3  # 2026-12 to 2027-02 are before it


def test_a_later_account_without_flat_movements_is_ignored(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    collect(api, capture, clock, months_from(2026, 12, 12))
    api.post(
        "/api/accounts",
        json={"name": "Ahorro", "kind": "bank", "start_date": "2027-03-01"},
    )
    write_capital(api, CAPITAL)

    assert read_on(api, clock, 2027, 12)["months_missing"] == 0


def test_without_capital_there_is_no_percentage_but_the_result_stays(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    collect(api, capture, clock, months_from(2026, 12, 12))

    answer = read_on(api, clock, 2027, 12)

    assert answer["capital_cents"] is None and answer["percent"] is None
    assert answer["months_missing"] == 0 and answer["result_cents"] == 321456


def test_the_months_not_squared_are_those_the_reconciliation_does_not_square(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    collect(api, capture, clock, months_from(2026, 12, 12))
    write_capital(api, CAPITAL)

    answer = read_on(api, clock, 2027, 12)

    # No statement was uploaded: no month is squared, and each says so by itself.
    assert answer["not_squared"] == answer["months"]
    for month in answer["months"]:
        squared = api.get("/api/reconciliation", params={"month": month}).json()
        assert not all(a["squared"] for a in squared["accounts"])


def test_an_asset_that_does_not_exist_has_no_return(api: TestClient) -> None:
    assert api.get("/api/assets/9999/return").status_code == 404


def test_a_month_of_the_old_spreadsheet_is_not_listed_as_not_squared(
    api: TestClient, store_path: Path, capture: Capture, clock: Clock
) -> None:
    collect(api, capture, clock, months_from(2026, 12, 12))
    load_total(store_path, "2027-03", "Ocio", -30000)

    answer = read_on(api, clock, 2027, 12)

    assert answer["not_squared"] == [m for m in answer["months"] if m != "2027-03"]
