"""The Summary's difference in three lines, what is still to go out, and income by category."""

from typing import Any

import test_measuring_the_flat_apart_from_the_month as flat_apart
from conftest import BIZUM_RECEIVED, add
from fastapi.testclient import TestClient
from test_managing_expense_rules import add_rule
from test_measuring_the_flat_apart_from_the_month import in_category
from test_proposing_an_incoming_payment import Capture, purchase
from test_proposing_an_incoming_payment_by_a_rule import RENT, TENANT, bizum
from test_reading_the_summary import summary

api = flat_apart.api  # its fixture: the demo with the flat's category and Fianza


def other_income(api: TestClient, capture: Capture) -> None:
    income = capture(BIZUM_RECEIVED).json()["movement_id"]  # 25,00 in Otros ingresos
    api.post(f"/api/movements/{income}/confirm")  # else the next expense claims it


def test_the_difference_has_a_personal_line_the_flats_result_and_the_total(
    api: TestClient, capture: Capture
) -> None:
    other_income(api, capture)
    add_rule(api, TENANT, "Rentas", **RENT)
    bizum(capture, "650,00")  # the rent
    in_category(api, capture, "62,00", "LUZ EJEMPLO ES", "Piso")
    in_category(api, capture, "12,40", "LIBRERIA EJEMPLO ES", "Formación")

    difference = summary(api, "2026-11")["difference"]

    assert difference == {
        "personal_cents": 2500 - 1240,
        "flat_cents": 65000 - 6200,
        "total_cents": 2500 - 1240 + 65000 - 6200,
    }


def test_a_flat_that_subtracts_lowers_the_total_and_leaves_the_personal_line(
    api: TestClient, capture: Capture
) -> None:
    other_income(api, capture)
    in_category(api, capture, "210,00", "AYUNTAMIENTO EJEMPLO ES", "Piso")

    assert summary(api, "2026-11")["difference"] == {
        "personal_cents": 2500,
        "flat_cents": -21000,
        "total_cents": 2500 - 21000,
    }


def test_what_is_expected_goes_apart_and_changes_no_figure(api: TestClient) -> None:
    before = summary(api, "2026-11")
    add(api, amount_cents=21130, category="Ocio", day=28)

    after = summary(api, "2026-11")

    assert before["expected_cents"] == 0
    assert after["expected_cents"] == 21130
    assert after["difference"] == before["difference"]
    assert after["year"] == before["year"]


def income_lines(body: dict[str, Any]) -> dict[str, Any]:
    return {c["category"]: c for c in body["income_by_category"]}


def test_income_by_category_opens_rentas_by_asset_with_its_result(
    api: TestClient, capture: Capture
) -> None:
    other_income(api, capture)
    add_rule(api, TENANT, "Rentas", **RENT)
    bizum(capture, "650,00")
    in_category(api, capture, "62,00", "LUZ EJEMPLO ES", "Piso")

    lines = income_lines(summary(api, "2026-11"))

    assert lines["Otros ingresos"]["cents"] == 2500
    assert lines["Otros ingresos"]["assets"] == []
    assert lines["Rentas"]["cents"] == 65000 - 6200
    assert lines["Rentas"]["assets"] == [{"asset": "Piso Ejemplo", "cents": 58800}]
    assert sum(c["cents"] for c in lines.values()) == 2500 + 58800


def test_a_flat_that_only_paid_still_shows_its_negative_result_under_rentas(
    api: TestClient, capture: Capture
) -> None:
    in_category(api, capture, "96,14", "AYUNTAMIENTO EJEMPLO ES", "Piso")

    lines = income_lines(summary(api, "2026-11"))

    # No rent category is known for the asset yet: its own name stands for it.
    assert lines["Piso Ejemplo"]["assets"] == [
        {"asset": "Piso Ejemplo", "cents": -9614}
    ]


def test_the_count_to_review_is_the_months_pending_expenses(
    api: TestClient, capture: Capture
) -> None:
    assert summary(api, "2026-11")["pending_expenses"] == 0
    purchase(
        capture, "04/11", "12,40", "LIBRERIA EJEMPLO ES"
    )  # pending until confirmed
    in_category(api, capture, "21,35", "CAFE EJEMPLO ES", "Ocio")  # confirmed

    assert summary(api, "2026-11")["pending_expenses"] == 1


def test_rent_entered_by_hand_and_an_assets_result_share_one_rentas_line(
    api: TestClient, capture: Capture
) -> None:
    add_rule(api, TENANT, "Rentas", **RENT)  # the asset's rent category, no rent yet
    income = capture(BIZUM_RECEIVED).json()["movement_id"]
    api.put(
        f"/api/movements/{income}/splits",
        json={"category": "Rentas", "asset": "Piso Ejemplo"},
    )
    in_category(api, capture, "62,00", "LUZ EJEMPLO ES", "Piso")

    body = summary(api, "2026-11")

    assert [c["category"] for c in body["income_by_category"]] == ["Rentas"]
    rentas = income_lines(body)["Rentas"]
    assert rentas["cents"] == 2500 - 6200
    assert rentas["assets"] == [{"asset": "Piso Ejemplo", "cents": 2500 - 6200}]


def test_a_renamed_rent_category_keeps_the_flats_negative_result(
    api: TestClient, capture: Capture
) -> None:
    add_rule(api, TENANT, "Rentas", **RENT)
    [rentas] = [
        c
        for c in api.get("/api/categories").json()["categories"]
        if c["name"] == "Rentas"
    ]
    api.patch(f"/api/categories/{rentas['id']}", json={"name": "Alquileres"})
    in_category(api, capture, "62,00", "LUZ EJEMPLO ES", "Piso")  # nothing collected

    lines = income_lines(summary(api, "2026-11"))

    assert list(lines) == ["Alquileres"]
    assert lines["Alquileres"]["assets"] == [{"asset": "Piso Ejemplo", "cents": -6200}]


def test_each_income_category_of_an_asset_keeps_its_own_amount(
    api: TestClient, capture: Capture
) -> None:
    api.post(
        "/api/categories",
        json={
            "name": "Alquiler temporal",
            "kind": "income",
            "description": "Estancias.",
        },
    )
    add_rule(api, TENANT, "Rentas", **RENT)
    add_rule(api, "Luis Pérez M.", "Alquiler temporal", **RENT)
    bizum(capture, "300,00")
    bizum(capture, "100,00", "Luis Pérez M.")
    in_category(api, capture, "62,00", "LUZ EJEMPLO ES", "Piso")

    body = summary(api, "2026-11")
    lines = income_lines(body)

    # What the asset paid is taken off its largest income category, once.
    assert lines["Alquiler temporal"]["cents"] == 10000
    assert lines["Rentas"]["cents"] == 30000 - 6200
    assert body["difference"]["flat_cents"] == 40000 - 6200


def test_each_assets_whole_result_is_given_apart_from_its_category_entries(
    api: TestClient, capture: Capture
) -> None:
    api.post(
        "/api/categories",
        json={
            "name": "Alquiler temporal",
            "kind": "income",
            "description": "Estancias.",
        },
    )
    add_rule(api, TENANT, "Rentas", **RENT)
    add_rule(api, "Luis Pérez M.", "Alquiler temporal", **RENT)
    bizum(capture, "300,00")
    bizum(capture, "100,00", "Luis Pérez M.")
    in_category(api, capture, "350,00", "REFORMA EJEMPLO ES", "Piso")

    body = summary(api, "2026-11")

    # An entry may be below zero (-50) while the asset made money (+50).
    assert income_lines(body)["Rentas"]["cents"] == -5000
    assert body["asset_results"] == [{"asset": "Piso Ejemplo", "cents": 5000}]
