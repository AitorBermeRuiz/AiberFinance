"""The Piso screen's year: one row per month, the year's total and the monthly average."""

from typing import Any

import test_measuring_the_flat_apart_from_the_month as flat_apart
from conftest import NOW, Clock
from fastapi.testclient import TestClient
from test_measuring_the_flat_apart_from_the_month import in_category
from test_proposing_an_incoming_payment import Capture
from test_reading_the_flats_month import flat_month, rented

api = flat_apart.api  # its fixture: the demo with the flat's category and Fianza


def flat_year(api: TestClient, year: int | None = None) -> dict[str, Any]:
    flat_id = api.get("/api/assets").json()["assets"][0]["id"]
    params = {} if year is None else {"year": year}
    answer = api.get(f"/api/assets/{flat_id}/year", params=params)
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body


def test_a_closed_year_has_twelve_rows_that_add_up_to_the_total_and_average_over_twelve(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    rented(api, capture)  # 640,00 collected on 5 November
    in_category(api, capture, "233,18", "PRESTAMO EJEMPLO ES", "Piso")
    clock.now = NOW.replace(year=2027, month=2, day=1)

    year = flat_year(api, 2026)

    assert year["asset"] == "Piso Ejemplo" and year["year"] == 2026
    assert [m["month"] for m in year["months"]] == [
        f"2026-{n:02}" for n in range(1, 13)
    ]
    assert [m["in_progress"] for m in year["months"]] == [False] * 12
    assert year["total_cents"] == sum(m["result_cents"] for m in year["months"])
    assert year["total_cents"] == 64000 - 23318
    assert year["average_cents"] == round((64000 - 23318) / 12)


def test_the_month_in_progress_is_starred_and_left_out_of_the_average_and_later_months_are_not_shown(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    rented(api, capture)
    clock.now = NOW.replace(month=12, day=18)

    year = flat_year(api)  # this year on the service's clock

    assert year["year"] == 2026
    assert [m["month"] for m in year["months"]][-2:] == ["2026-11", "2026-12"]
    assert [m["in_progress"] for m in year["months"]] == [False] * 11 + [True]
    assert year["total_cents"] == 64000
    assert year["average_cents"] == round(64000 / 11)  # January to November


def test_a_year_whose_only_month_is_in_progress_has_no_average_yet(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    clock.now = NOW.replace(year=2027, month=1, day=3)

    year = flat_year(api)

    assert [m["month"] for m in year["months"]] == ["2027-01"]
    assert year["average_cents"] is None


def test_each_row_equals_that_months_month_view(
    api: TestClient, capture: Capture
) -> None:
    rented(api, capture)
    in_category(api, capture, "287,63", "AYUNTAMIENTO EJEMPLO ES", "Piso")

    row = next(m for m in flat_year(api)["months"] if m["month"] == "2026-11")

    month = flat_month(api, "2026-11")
    assert row == {
        "month": "2026-11",
        "collected_cents": month["collected_cents"],
        "paid_cents": month["paid_cents"],
        "result_cents": month["result_cents"],
        "in_progress": True,
        "sheets": False,
    }


def test_the_years_to_pick_are_those_with_movements_of_the_flat(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    rented(api, capture)
    clock.now = NOW.replace(year=2027, month=2, day=1)

    assert flat_year(api, 2026)["years"] == [
        2026,
        2027,
    ]  # and this year, with or without


def test_a_year_ahead_is_not_one_to_pick(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    clock.now = NOW.replace(year=2027, month=3, day=1)
    rented(api, capture)  # a rent dated next year, from where the service stands
    clock.now = NOW

    assert flat_year(api)["years"] == [2026]  # this year, which has no movement yet


def test_an_asset_that_does_not_exist_is_refused(api: TestClient) -> None:
    assert api.get("/api/assets/999/year").status_code == 404
