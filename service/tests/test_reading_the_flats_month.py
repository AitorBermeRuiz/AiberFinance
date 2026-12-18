"""The Piso screen's month: collected, paid line by line, planned, expected and the result."""

from typing import Any

import test_measuring_the_flat_apart_from_the_month as flat_apart
from conftest import BIZUM_RECEIVED, Clock, add
from fastapi.testclient import TestClient
from test_managing_expense_rules import add_rule
from test_measuring_the_flat_apart_from_the_month import in_category
from test_proposing_an_incoming_payment import Capture
from test_proposing_an_incoming_payment_by_a_rule import RENT, TENANT, bizum
from test_reading_the_summary import summary

api = flat_apart.api  # its fixture: the demo with the flat's category and Fianza


def flat_month(api: TestClient, of: str = "2026-11") -> dict[str, Any]:
    flat_id = api.get("/api/assets").json()["assets"][0]["id"]
    answer = api.get(f"/api/assets/{flat_id}/month", params={"month": of})
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body


def rented(api: TestClient, capture: Capture) -> None:
    add_rule(api, TENANT, "Rentas", **RENT)
    bizum(capture, "640,00")


def test_the_month_collects_the_rent_and_pays_line_by_line(
    api: TestClient, capture: Capture
) -> None:
    rented(api, capture)
    in_category(api, capture, "233,18", "PRESTAMO EJEMPLO ES", "Piso")
    in_category(api, capture, "41,27", "SEGUROS EJEMPLO ES", "Piso")
    in_category(api, capture, "13,50", "COMUNIDAD EJEMPLO ES", "Piso")

    month = flat_month(api)

    assert month["asset"] == "Piso Ejemplo"
    assert month["collected_cents"] == 64000
    assert [(c["date"], c["cents"]) for c in month["collected"]] == [
        ("2026-11-05", 64000)
    ]
    assert month["paid_cents"] == 23318 + 4127 + 1350
    assert [(p["name"], p["cents"]) for p in month["paid"]] == [
        ("PRESTAMO EJEMPLO ES", 23318),
        ("SEGUROS EJEMPLO ES", 4127),
        ("COMUNIDAD EJEMPLO ES", 1350),
    ]
    assert month["result_cents"] == 35205
    assert month["planned_cents"] == 30000  # the demo's cap of Piso


def test_a_month_without_rent_shows_zero_collected_and_a_negative_result(
    api: TestClient, capture: Capture
) -> None:
    in_category(api, capture, "210,00", "AYUNTAMIENTO EJEMPLO ES", "Piso")

    month = flat_month(api)

    assert month["collected_cents"] == 0 and month["collected"] == []
    assert month["result_cents"] == -21000


def test_a_yearly_payment_is_a_line_of_paid_and_is_noted_beside_it(
    api: TestClient, capture: Capture
) -> None:
    rented(api, capture)
    add(
        api,
        match_text="AYUNTAMIENTO EJEMPLO ES",
        display_name="IBI",
        amount_cents=28763,
        frequency="yearly",
        month=11,
        day=4,
        category="Piso",
    )
    in_category(api, capture, "287,63", "AYUNTAMIENTO EJEMPLO ES", "Piso")

    month = flat_month(api)

    assert [(p["name"], p["cents"]) for p in month["paid"]] == [("IBI", 28763)]
    assert [p["yearly"] for p in month["paid"]] == [True]
    assert month["result_cents"] == 64000 - 28763


def test_a_payment_still_expected_is_listed_apart_and_only_the_result_with_it_takes_it_off(
    api: TestClient, capture: Capture
) -> None:
    rented(api, capture)
    in_category(api, capture, "41,27", "SEGUROS EJEMPLO ES", "Piso")
    add(
        api,
        match_text="PRESTAMO EJEMPLO ES",
        display_name="Préstamo",
        amount_cents=23318,
        day=28,
        category="Piso",
    )
    add(api, amount_cents=3500, day=28, category="Ocio")  # personal: not the flat's

    month = flat_month(api)

    assert month["paid_cents"] == 4127
    assert month["expected"] == [{"name": "Préstamo", "day": 28, "cents": 23318}]
    assert month["expected_cents"] == 23318
    assert month["result_cents"] == 64000 - 4127
    assert month["result_with_expected_cents"] == 64000 - 4127 - 23318


def test_a_bill_the_tenant_pays_back_leaves_paid_unchanged_once_refunded(
    api: TestClient, capture: Capture
) -> None:
    rented(api, capture)
    power = in_category(api, capture, "58,40", "LUZ EJEMPLO ES", "Piso")
    payback = bizum(capture, "58,40", "Luis Pérez M.")
    api.put(f"/api/movements/{payback}/splits", json={"refund_of": power})

    month = flat_month(api)

    assert month["paid_cents"] == 0
    assert [
        (p["cents"], p["cost_cents"], p["refunded_cents"]) for p in month["paid"]
    ] == [(0, 5840, 5840)]
    assert month["result_cents"] == 64000


def last_month_was_rented(api: TestClient, capture: Capture, clock: Clock) -> None:
    """A rent dated 5 October; the clock goes on to November."""
    clock.now = clock.now.replace(month=10)
    rented(api, capture)
    clock.now = clock.now.replace(month=11)


def test_the_rent_is_not_collected_from_the_tenth_when_none_is_dated_in_the_month(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    last_month_was_rented(api, capture, clock)
    clock.now = clock.now.replace(day=9)
    assert flat_month(api)["rent_not_collected"] is False
    assert summary(api, "2026-11")["rent_not_collected"] is False

    clock.now = clock.now.replace(day=10)
    assert flat_month(api)["rent_not_collected"] is True
    assert summary(api, "2026-11")["rent_not_collected"] is True


def test_an_income_of_another_asset_does_not_raise_the_rent_notice(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    api.post("/api/assets", json={"name": "Cuenta remunerada Ejemplo"})
    clock.now = clock.now.replace(month=10)
    income = capture(BIZUM_RECEIVED).json()["movement_id"]
    api.put(
        f"/api/movements/{income}/splits",
        json={"category": "Rentas", "asset": "Cuenta remunerada Ejemplo"},
    )
    clock.now = clock.now.replace(month=11, day=10)

    assert summary(api, "2026-11")["rent_not_collected"] is False


def test_a_month_before_the_first_rent_has_no_notice(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    last_month_was_rented(api, capture, clock)
    clock.now = clock.now.replace(day=10)

    assert flat_month(api, "2026-09")["rent_not_collected"] is False
    assert summary(api, "2026-09")["rent_not_collected"] is False
    assert flat_month(api, "2026-10")["rent_not_collected"] is False


def test_a_flat_never_rented_has_no_notice(api: TestClient, clock: Clock) -> None:
    clock.now = clock.now.replace(day=10)

    assert flat_month(api)["rent_not_collected"] is False
    assert summary(api, "2026-11")["rent_not_collected"] is False


def test_a_pending_rent_dated_in_the_month_silences_the_notice(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    last_month_was_rented(api, capture, clock)
    power = in_category(api, capture, "58,40", "LUZ EJEMPLO ES", "Piso")
    marked = api.put(
        f"/api/movements/{power}/expected-refund", json={"amount_cents": 5840}
    )
    assert marked.status_code == 200, marked.text
    bizum(capture, "698,40")  # the rent and the bill: the rent part waits, pending
    clock.now = clock.now.replace(day=10)

    assert api.get("/api/inbox").json()["count"] == 1

    assert flat_month(api)["rent_not_collected"] is False
    assert summary(api, "2026-11")["rent_not_collected"] is False


def test_the_months_income_is_the_personal_income_plus_the_flats_result(
    api: TestClient, capture: Capture
) -> None:
    rented(api, capture)
    in_category(api, capture, "233,18", "PRESTAMO EJEMPLO ES", "Piso")

    totals = summary(api, "2026-11")["year"][-1]

    assert totals["income_cents"] == 0 + flat_month(api)["result_cents"]


def test_an_asset_that_does_not_exist_is_a_404(api: TestClient) -> None:
    assert api.get("/api/assets/99/month").status_code == 404
