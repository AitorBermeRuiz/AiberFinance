"""The Piso screen's month: collected, paid line by line, planned, expected and the result."""

from typing import Any

import test_measuring_the_flat_apart_from_the_month as flat_apart
from fastapi.testclient import TestClient
from test_managing_expense_rules import add_rule
from test_measuring_the_flat_apart_from_the_month import in_category
from test_proposing_an_incoming_payment import Capture
from test_proposing_an_incoming_payment_by_a_rule import RENT, TENANT, bizum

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
