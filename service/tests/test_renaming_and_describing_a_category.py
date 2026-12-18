from typing import Any

from fastapi.testclient import TestClient


def category_id(api: TestClient, name: str) -> int:
    found = {
        c["name"]: c["id"] for c in api.get("/api/categories").json()["categories"]
    }
    return int(found[name])


def test_a_rename_shows_on_its_movements_and_rules(
    api: TestClient, capture: Any
) -> None:
    movement = capture(
        "Openbank info: pago con tu tarjeta **0000 el 03/11 13:45 por 12,40 EUR en "
        "TIENDA ROPA EJEMPLO ES."
    ).json()["movement_id"]
    api.put(f"/api/movements/{movement}/splits", json={"category": "Ropa"})
    api.post("/api/rules", json={"match_text": "TIENDA ROPA", "category": "Ropa"})

    answer = api.patch(
        f"/api/categories/{category_id(api, 'Ropa')}", json={"name": "Ropa y calzado"}
    )

    assert answer.status_code == 200
    assert (
        answer.json()["summary"] == "Renombrada la categoría «Ropa» a «Ropa y calzado»."
    )
    assert (
        api.get(f"/api/movements/{movement}").json()["splits"][0]["category"]
        == "Ropa y calzado"
    )
    assert api.get("/api/rules").json()["rules"][0]["category"] == "Ropa y calzado"


def test_the_description_changes_what_the_ai_is_sent(
    api: TestClient, ai: Any, capture: Any
) -> None:
    api.patch(
        f"/api/categories/{category_id(api, 'Ocio')}",
        json={"description": "Solo los restaurantes."},
    )
    ai.answer = "Ocio"

    capture(
        "Openbank info: pago con tu tarjeta **0000 el 03/11 13:45 por 12,40 EUR en "
        "RESTAURANTE EJEMPLO ES."
    )

    sent = dict(ai.questions[0].categories)
    assert sent["Ocio"] == "Solo los restaurantes."


def test_a_name_in_use_is_refused(api: TestClient) -> None:
    answer = api.patch(
        f"/api/categories/{category_id(api, 'Ropa')}", json={"name": "Ocio"}
    )

    assert answer.status_code == 409


def test_a_fixed_category_keeps_its_name_but_can_be_described(api: TestClient) -> None:
    otros = category_id(api, "Otros")

    assert (
        api.patch(f"/api/categories/{otros}", json={"name": "Varios"}).status_code
        == 409
    )
    assert (
        api.patch(
            f"/api/categories/{otros}", json={"description": "Lo demás."}
        ).status_code
        == 200
    )


def test_a_category_that_does_not_exist_is_a_404(api: TestClient) -> None:
    assert api.patch("/api/categories/9999", json={"name": "Nada"}).status_code == 404


def test_only_the_latest_change_to_a_category_can_be_undone(
    api: TestClient,
) -> None:
    ropa = category_id(api, "Ropa")
    first = api.patch(f"/api/categories/{ropa}", json={"name": "Ropa y calzado"}).json()
    second = api.patch(
        f"/api/categories/{ropa}", json={"description": "Todo lo que se viste."}
    ).json()

    assert api.post(f"/api/changes/{first['change_id']}/undo").status_code == 409
    assert api.post(f"/api/changes/{second['change_id']}/undo").status_code == 200
    assert (
        api.get("/api/categories").json()["categories"][5]["name"] == "Ropa y calzado"
    )


def test_a_change_that_changes_nothing_is_refused_and_both_changes_are_told(
    api: TestClient,
) -> None:
    ropa = category_id(api, "Ropa")
    before = api.get("/api/changes").json()

    assert api.patch(f"/api/categories/{ropa}", json={}).status_code == 422
    assert (
        api.patch(f"/api/categories/{ropa}", json={"name": "Ropa"}).status_code == 422
    )
    assert api.get("/api/changes").json() == before

    both = api.patch(
        f"/api/categories/{ropa}", json={"name": "Vestir", "description": "Todo."}
    )
    assert both.json()["summary"] == (
        "Renombrada la categoría «Ropa» a «Vestir» y cambiada su descripción."
    )


def test_a_rename_is_not_undone_when_its_old_name_was_taken_since(
    api: TestClient,
) -> None:
    hogar = category_id(api, "Hogar")
    rename = api.patch(f"/api/categories/{hogar}", json={"name": "Casa"}).json()
    api.post(
        "/api/categories",
        json={
            "name": "hogar",
            "kind": "expense",
            "description": "Otra.",
            "cap_cents": 1000,
        },
    )

    assert api.post(f"/api/changes/{rename['change_id']}/undo").status_code == 409
    names = [c["name"] for c in api.get("/api/categories").json()["categories"]]
    assert "Casa" in names and "Hogar" not in names
