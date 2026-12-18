"""Rentas is one income category whose incomes say what paid them: whoever classifies one
gives its asset, or it is refused."""

from typing import Any

import test_measuring_the_flat_apart_from_the_month as flat_apart
from conftest import BIZUM_RECEIVED
from fastapi.testclient import TestClient
from test_managing_expense_rules import add_rule
from test_proposing_an_incoming_payment import Capture
from test_proposing_an_incoming_payment_by_a_rule import RENT, TENANT, bizum
from test_reading_the_summary import summary
from test_summary_difference import income_lines

api = flat_apart.api  # its fixture: the demo with the flat's category and Fianza

FLAT = "Piso Ejemplo"
SAVINGS = "Cuenta remunerada Ejemplo"
NEEDS_ASSET = "Un ingreso de Rentas necesita su origen: di qué lo paga."


def pending_income(capture: Capture) -> int:
    movement_id: int = capture(BIZUM_RECEIVED).json()["movement_id"]
    return movement_id


def test_choosing_rentas_without_an_asset_is_refused_and_nothing_changes(
    api: TestClient, capture: Capture
) -> None:
    income = pending_income(capture)

    answer = api.put(
        f"/api/movements/{income}/splits",
        json={"category": "Rentas"},
    )

    assert (answer.status_code, answer.json()["detail"]) == (422, NEEDS_ASSET)
    assert api.get(f"/api/movements/{income}").json()["status"] == "pending"


def test_a_new_asset_counts_whole_in_the_income_by_asset(
    api: TestClient, capture: Capture
) -> None:
    assert api.post("/api/assets", json={"name": SAVINGS}).status_code == 200
    income = pending_income(capture)

    api.put(
        f"/api/movements/{income}/splits",
        json={"category": "Rentas", "asset": SAVINGS},
    )

    rentas = income_lines(summary(api, "2026-11"))["Rentas"]
    assert rentas["assets"] == [{"asset": SAVINGS, "cents": 2500}]


def test_an_asset_on_another_income_category_is_refused(
    api: TestClient, capture: Capture
) -> None:
    income = pending_income(capture)

    answer = api.put(
        f"/api/movements/{income}/splits",
        json={"category": "Nómina", "asset": FLAT},
    )

    assert answer.status_code == 422


def test_an_unknown_asset_is_refused(api: TestClient, capture: Capture) -> None:
    income = pending_income(capture)

    answer = api.put(
        f"/api/movements/{income}/splits",
        json={"category": "Rentas", "asset": "Acciones Ejemplo"},
    )

    assert answer.status_code == 422


def test_every_part_of_a_split_income_in_rentas_needs_its_asset(
    api: TestClient, capture: Capture
) -> None:
    income = pending_income(capture)
    parts = [
        {"amount_cents": 1000, "category": "Rentas", "asset": FLAT},
        {"amount_cents": 1500, "category": "Rentas"},
    ]

    answer = api.put(f"/api/movements/{income}/splits", json={"parts": parts})

    assert (answer.status_code, answer.json()["detail"]) == (422, NEEDS_ASSET)


def test_confirming_a_payment_proposed_as_rentas_without_an_asset_is_refused(
    api: TestClient, capture: Capture
) -> None:
    first = bizum(capture, "31,47", "Luis Pérez M.")
    api.put(
        f"/api/movements/{first}/splits", json={"category": "Rentas", "asset": FLAT}
    )
    again = bizum(capture, "31,47", "Luis Pérez M.")  # memory proposes Rentas

    answer = api.post(f"/api/movements/{again}/confirm")

    assert (answer.status_code, answer.json()["detail"]) == (422, NEEDS_ASSET)
    assert api.get(f"/api/movements/{again}").json()["status"] == "pending"


def test_a_rule_into_rentas_needs_its_asset(api: TestClient) -> None:
    rule = {"kind": "income", "category": "Rentas", "match_text": TENANT}

    answer = api.post("/api/rules", json=rule)

    assert (answer.status_code, answer.json()["detail"]) == (422, NEEDS_ASSET)
    assert api.post("/api/rules", json=rule | {"asset": FLAT}).status_code == 200


def test_a_hand_entry_in_rentas_needs_its_asset(api: TestClient) -> None:
    entry = {
        "account": "Efectivo",
        "amount_cents": 31000,
        "date": "2026-11-12",
        "category": "Rentas",
    }

    refused = api.post("/api/movements", json=entry)
    kept = api.post("/api/movements", json=entry | {"asset": FLAT})

    assert (refused.status_code, refused.json()["detail"]) == (422, NEEDS_ASSET)
    assert kept.status_code == 200


def test_the_deposit_the_owner_keeps_counts_as_the_flats_income_that_month(
    api: TestClient, capture: Capture
) -> None:
    add_rule(api, TENANT, "Rentas", **RENT)
    bizum(capture, "650,00")  # the rent
    before = flat_apart.month(api)["income_cents"]

    api.post(
        "/api/movements",
        json={
            "account": "Efectivo",
            "amount_cents": 31000,
            "date": "2026-11-12",
            "category": "Rentas",
            "asset": FLAT,
            "memo": "Fianza que me quedo",
        },
    )

    assert flat_apart.month(api)["income_cents"] == before + 31000
    rentas = income_lines(summary(api, "2026-11"))["Rentas"]
    assert rentas["assets"] == [{"asset": FLAT, "cents": 65000 + 31000}]


def test_an_asset_is_added_by_name_once(api: TestClient) -> None:
    added = api.post("/api/assets", json={"name": SAVINGS})
    again = api.post("/api/assets", json={"name": SAVINGS})
    blank = api.post("/api/assets", json={"name": "  "})

    assert added.status_code == 200
    assert added.json()["name"] == SAVINGS
    assert again.status_code == 409
    assert blank.status_code == 422
    assert [a["name"] for a in api.get("/api/assets").json()["assets"]] == [
        SAVINGS,
        FLAT,
    ]


def test_the_flats_asset_is_fixed_and_a_new_one_is_not(api: TestClient) -> None:
    api.post("/api/assets", json={"name": SAVINGS})

    fixed = {a["name"]: a["fixed"] for a in api.get("/api/assets").json()["assets"]}

    assert fixed == {FLAT: True, SAVINGS: False}


def test_a_category_added_as_counting_in_nothing_changes_no_figure_but_the_balance(
    api: TestClient,
) -> None:
    added = api.post(
        "/api/categories",
        json={
            "name": "Fianza devuelta",
            "kind": "expense",
            "description": "La fianza que paso de vuelta al inquilino.",
            "counts_in_totals": False,
        },
    )
    assert added.status_code == 200, added.text
    budget_before = api.get("/api/budget", params={"month": "2026-11"}).json()
    month_before = flat_apart.month(api)
    cash_before = balance(api, "Efectivo")

    entered = api.post(
        "/api/movements",
        json={
            "account": "Efectivo",
            "amount_cents": -31000,
            "date": "2026-11-12",
            "category": "Fianza devuelta",
        },
    )

    assert entered.status_code == 200, entered.text
    assert api.get("/api/budget", params={"month": "2026-11"}).json() == budget_before
    assert flat_apart.month(api) == month_before
    assert balance(api, "Efectivo") == cash_before - 31000


def test_a_category_counting_in_nothing_takes_no_cap(api: TestClient) -> None:
    new: dict[str, Any] = {
        "name": "Fianza devuelta",
        "kind": "expense",
        "description": "La fianza que paso de vuelta al inquilino.",
        "counts_in_totals": False,
        "cap_cents": 100,
    }

    assert api.post("/api/categories", json=new).status_code == 422


def balance(api: TestClient, account: str) -> int:
    [found] = [
        a for a in api.get("/api/accounts").json()["accounts"] if a["name"] == account
    ]
    cents: int = found["balance_cents"]
    return cents


def test_a_hand_entry_with_an_asset_but_no_category_is_refused(api: TestClient) -> None:
    entry = {"account": "Efectivo", "date": "2026-11-12", "asset": FLAT}

    for cents in (-1240, 31000):
        answer = api.post("/api/movements", json=entry | {"amount_cents": cents})

        assert answer.status_code == 422, answer.text
        assert (
            answer.json()["detail"] == "Un origen solo se da con la categoría Rentas."
        )


def test_rentas_cannot_be_renamed_or_retired(api: TestClient) -> None:
    categories = api.get("/api/categories").json()["categories"]
    rentas = next(c for c in categories if c["name"] == "Rentas")
    nomina = next(c for c in categories if c["name"] == "Nómina")

    renamed = api.patch(f"/api/categories/{rentas['id']}", json={"name": "Alquileres"})
    retired = api.post(
        f"/api/categories/{rentas['id']}/retire", json={"merge_into": nomina["id"]}
    )

    assert rentas["fixed"] is True
    assert renamed.status_code == retired.status_code == 409
    assert "fija" in renamed.json()["detail"]


def test_an_income_rule_with_an_asset_outside_rentas_is_refused(
    api: TestClient,
) -> None:
    rule = {"kind": "income", "category": "Nómina", "match_text": TENANT}

    answer = api.post("/api/rules", json=rule | {"asset": FLAT})

    assert answer.status_code == 422
    assert answer.json()["detail"] == "Solo un ingreso de Rentas lleva origen."


def test_an_asset_beside_parts_is_refused(api: TestClient, capture: Capture) -> None:
    income = pending_income(capture)
    parts = [{"amount_cents": 2500, "category": "Rentas", "asset": FLAT}]

    answer = api.put(
        f"/api/movements/{income}/splits", json={"parts": parts, "asset": FLAT}
    )

    assert answer.status_code == 422


def test_a_movement_says_the_asset_of_its_rentas_income(api: TestClient) -> None:
    entry = {
        "account": "Efectivo",
        "amount_cents": 31000,
        "date": "2026-11-12",
        "category": "Rentas",
        "asset": FLAT,
    }

    entered = api.post("/api/movements", json=entry).json()

    assert entered["splits"][0]["asset"] == FLAT


def test_an_asset_named_as_another_in_any_case_is_refused(api: TestClient) -> None:
    answer = api.post("/api/assets", json={"name": FLAT.upper()})

    assert answer.status_code == 409


def test_an_income_category_counting_in_nothing_is_kept_out_of_the_figures(
    api: TestClient,
) -> None:
    added = api.post(
        "/api/categories",
        json={
            "name": "Fianza recibida",
            "kind": "income",
            "description": "La fianza que paga el inquilino y se guarda.",
            "counts_in_totals": False,
        },
    )
    assert added.status_code == 200, added.text
    before = flat_apart.month(api)
    cash_before = balance(api, "Efectivo")

    entered = api.post(
        "/api/movements",
        json={
            "account": "Efectivo",
            "amount_cents": 31000,
            "date": "2026-11-12",
            "category": "Fianza recibida",
        },
    )

    assert entered.status_code == 200, entered.text
    assert flat_apart.month(api) == before
    assert balance(api, "Efectivo") == cash_before + 31000


def test_the_deposit_the_owner_keeps_is_collected_on_the_flats_month(
    api: TestClient, capture: Capture
) -> None:
    add_rule(api, TENANT, "Rentas", **RENT)
    bizum(capture, "650,00")  # the rent
    before = collected(api)

    api.post(
        "/api/movements",
        json={
            "account": "Efectivo",
            "amount_cents": 31000,
            "date": "2026-11-12",
            "category": "Rentas",
            "asset": FLAT,
            "memo": "Fianza que me quedo",
        },
    )

    assert collected(api) == before + 31000


def collected(api: TestClient) -> int:
    flat_id = api.get("/api/assets").json()["assets"][0]["id"]
    month = api.get(f"/api/assets/{flat_id}/month", params={"month": "2026-11"})
    cents: int = month.json()["collected_cents"]
    return cents
