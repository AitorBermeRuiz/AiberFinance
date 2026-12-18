"""The Budget's Year view: spending per category and month with each month's cap beside
it, the years to choose from and the last five closed years."""

from collections.abc import Callable
from datetime import datetime
from typing import Any

import httpx2
from conftest import CARD_PURCHASE, NOW, Clock
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]


def spend(
    api: TestClient,
    capture: Capture,
    clock: Clock,
    when: datetime,
    amount: str,
    category: str,
) -> None:
    """A made-up card purchase on that day, put in the category."""
    clock.now = when
    notice = CARD_PURCHASE.replace("03/11", when.strftime("%d/%m")).replace(
        "12,40", amount
    )
    movement = capture(notice).json()["movement_id"]
    answer = api.put(f"/api/movements/{movement}/splits", json={"category": category})
    assert answer.status_code == 200, answer.text
    clock.now = NOW


def year_view(api: TestClient, year: int | None = None) -> dict[str, Any]:
    params = {} if year is None else {"year": year}
    answer = api.get("/api/budget/year", params=params)
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body


def row(view: dict[str, Any], category: str) -> dict[str, Any]:
    found: dict[str, Any] = next(
        c for c in view["categories"] if c["category"] == category
    )
    return found


def category_id(api: TestClient, name: str) -> int:
    found = {
        c["name"]: c["id"] for c in api.get("/api/categories").json()["categories"]
    }
    return int(found[name])


def test_each_category_row_adds_up_to_its_months_expenses(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    spend(api, capture, clock, NOW.replace(month=9, day=3), "12,40", "Ocio")
    spend(api, capture, clock, NOW.replace(month=9, day=4), "7,00", "Hogar")
    spend(api, capture, clock, NOW.replace(month=11, day=3), "21,30", "Ocio")

    view = year_view(api)

    assert view["year"] == 2026 and view["has_data"] is True
    assert [m["month"] for m in view["months"]] == [
        f"2026-{n:02}" for n in range(1, 12)
    ]
    for index, month in enumerate(view["months"]):
        assert month["expenses_cents"] == sum(
            c["months"][index]["spent_cents"] for c in view["categories"]
        )
    assert [m["expenses_cents"] for m in view["months"][8:]] == [1940, 0, 2130]
    assert [m["in_progress"] for m in view["months"]] == [False] * 10 + [True]


def test_each_month_carries_the_cap_beside_what_was_spent(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    spend(api, capture, clock, NOW.replace(month=9, day=3), "12,40", "Ocio")
    api.put(
        f"/api/categories/{category_id(api, 'Ocio')}/cap",
        json={"amount_cents": 20150, "from_month": "2026-09"},
    )

    ocio = row(year_view(api), "Ocio")

    assert [(m["spent_cents"], m["cap_cents"]) for m in ocio["months"][7:10]] == [
        (0, 18340),
        (1240, 20150),
        (0, 20150),
    ]


def test_a_cap_lists_every_amount_with_the_month_it_started_and_the_one_before(
    api: TestClient,
) -> None:
    api.put(
        f"/api/categories/{category_id(api, 'Ocio')}/cap",
        json={"amount_cents": 20150, "from_month": "2026-09"},
    )

    changes = row(year_view(api), "Ocio")["cap_changes"]

    assert [(c["amount_cents"], c["previous_cents"]) for c in changes] == [
        (18340, None),
        (20150, 18340),
    ]
    assert changes[1]["from_month"] == "2026-09"


def test_the_years_to_choose_are_those_with_movements_and_this_one_always(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    assert year_view(api)["years"] == [2026]
    spend(api, capture, clock, NOW.replace(year=2024, month=3, day=3), "12,40", "Ocio")

    view = year_view(api)

    assert view["years"] == [2024, 2026]
    assert year_view(api, 2025)["has_data"] is False
    assert year_view(api, 2025)["figures"] is None


def test_the_five_year_view_has_only_closed_years_with_their_categories(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    spend(api, capture, clock, NOW.replace(year=2025, month=3, day=3), "12,40", "Ocio")
    spend(api, capture, clock, NOW.replace(year=2025, month=4, day=3), "10,00", "Hogar")
    spend(api, capture, clock, NOW.replace(year=2024, month=4, day=3), "31,10", "Ocio")
    spend(api, capture, clock, NOW.replace(month=10, day=3), "99,00", "Ocio")

    view = year_view(api)

    assert [y["year"] for y in view["closed_years"]] == [2024, 2025]
    closed = view["closed_years"][1]
    assert closed["expenses_cents"] == 2240
    assert {c["category"]: c["spent_cents"] for c in closed["categories"]}[
        "Ocio"
    ] == 1240
    assert view["average_closed_expenses_cents"] == round((3110 + 2240) / 2)


def test_a_year_in_progress_is_measured_over_its_complete_months_against_the_year_before(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    spend(api, capture, clock, NOW.replace(year=2025, month=3, day=3), "10,00", "Ocio")
    spend(api, capture, clock, NOW.replace(year=2025, month=11, day=3), "50,00", "Ocio")
    spend(api, capture, clock, NOW.replace(month=3, day=3), "21,30", "Ocio")
    spend(
        api, capture, clock, NOW.replace(month=11, day=3), "41,70", "Ocio"
    )  # in progress

    view = year_view(api)

    assert view["figures"]["expenses_cents"] == 2130  # January to October
    assert view["previous_year"] == {
        "year": 2025,
        "expenses_cents": 1000,  # the same ten months: November is left out
        "income_cents": 0,
        "difference_cents": -1000,
        "difference_percent": None,
    }
    assert view["most_spent_month"] == {"month": "2026-03", "expenses_cents": 2130}
    assert [m["cumulative_difference_cents"] for m in view["months"][-3:]] == [
        -2130,
        -2130,
        None,
    ]


def test_a_retired_category_still_shows_in_the_months_it_had_a_cap(
    api: TestClient, clock: Clock
) -> None:
    clock.now = NOW.replace(month=9, day=1)
    answer = api.post(
        f"/api/categories/{category_id(api, 'Ropa')}/retire",
        json={"merge_into": category_id(api, "Otros")},
    )
    assert answer.status_code == 200, answer.text
    clock.now = NOW

    ropa = row(year_view(api), "Ropa")

    assert ropa["retired"] is True
    assert [m["cap_cents"] is not None for m in ropa["months"]] == [True] * 8 + [
        False
    ] * 3
    assert row(year_view(api), "Otros")["retired"] is False


def test_a_year_whose_income_is_below_zero_has_no_share_of_it(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    # A flat that lost money (ADR 0006): its bill with no rent takes income below zero.
    spend(api, capture, clock, NOW.replace(month=9, day=3), "12,40", "Piso")

    figures = year_view(api)["figures"]

    assert figures["income_cents"] == -1240
    assert figures["difference_percent"] is None


def test_this_year_is_offered_but_has_no_data_until_it_has_a_movement(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    empty = year_view(api)
    assert empty["years"] == [2026] and empty["has_data"] is False
    assert empty["figures"] is None

    spend(api, capture, clock, NOW.replace(month=9, day=3), "12,40", "Ocio")

    assert year_view(api)["has_data"] is True
