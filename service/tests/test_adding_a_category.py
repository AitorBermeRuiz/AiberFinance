from typing import Any

from fastapi.testclient import TestClient

MASCOTAS = {
    "name": "Mascotas",
    "kind": "expense",
    "description": "Comida y veterinario.",
    "cap_cents": 3860,
}


def budget_row(api: TestClient, category: str) -> dict[str, Any] | None:
    rows = api.get("/api/budget", params={"month": "2026-11"}).json()["categories"]
    return next((c for c in rows if c["category"] == category), None)


def test_an_expense_category_appears_in_the_budget_the_pickers_and_the_ais_list(
    api: TestClient, ai: Any
) -> None:
    answer = api.post("/api/categories", json=MASCOTAS)

    assert answer.status_code == 200
    assert (
        answer.json()["summary"]
        == "Añadida la categoría «Mascotas» con un tope de 38,60 €."
    )
    row = budget_row(api, "Mascotas")
    assert row and (row["cap_cents"], row["description"]) == (
        3860,
        "Comida y veterinario.",
    )
    picked = {c["name"]: c for c in api.get("/api/categories").json()["categories"]}
    assert picked["Mascotas"]["cap_cents"] == 3860
    assert picked["Mascotas"]["fixed"] is False
    assert "Mascotas" in [
        c["name"] for c in api.get("/api/categories").json()["categories"]
    ]


def test_an_income_category_is_added_without_a_cap(api: TestClient) -> None:
    income = {
        "name": "Intereses",
        "kind": "income",
        "description": "Lo que paga el banco.",
    }

    assert api.post("/api/categories", json=income).status_code == 200
    assert (
        api.post(
            "/api/categories", json=income | {"name": "Becas", "cap_cents": 100}
        ).status_code
        == 422
    )


def test_an_expense_category_needs_its_cap(api: TestClient) -> None:
    answer = api.post("/api/categories", json={**MASCOTAS, "cap_cents": None})

    assert answer.status_code == 422
    assert answer.json()["detail"] == "Una categoría de gasto necesita su tope."


def test_a_name_in_use_is_refused_in_any_case_and_nothing_is_added(
    api: TestClient,
) -> None:
    before = (api.get("/api/categories").json(), api.get("/api/changes").json())

    answer = api.post("/api/categories", json={**MASCOTAS, "name": "ocio"})

    assert answer.status_code == 409
    assert (
        answer.json()["detail"]
        == "Ya hay una categoría llamada «ocio», aunque esté retirada."
    )
    assert (api.get("/api/categories").json(), api.get("/api/changes").json()) == before


def test_adding_a_category_can_be_undone(api: TestClient) -> None:
    before = api.get("/api/categories").json()
    change = api.post("/api/categories", json=MASCOTAS).json()["change_id"]

    assert api.post(f"/api/changes/{change}/undo").status_code == 200

    assert api.get("/api/categories").json() == before
    assert budget_row(api, "Mascotas") is None


def test_adding_a_category_cannot_be_undone_once_a_movement_is_in_it(
    api: TestClient, capture: Any
) -> None:
    change = api.post("/api/categories", json=MASCOTAS).json()["change_id"]
    movement = capture(
        "Openbank info: pago con tu tarjeta **0000 el 03/11 13:45 por 12,40 EUR en "
        "VETERINARIO EJEMPLO ES."
    ).json()["movement_id"]
    api.put(f"/api/movements/{movement}/splits", json={"category": "Mascotas"})

    answer = api.post(f"/api/changes/{change}/undo")

    assert answer.status_code == 409
    assert budget_row(api, "Mascotas") is not None
