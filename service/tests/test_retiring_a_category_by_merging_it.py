from typing import Any

from fastapi.testclient import TestClient

HOGAR_BILL = (
    "Openbank info: pago con tu tarjeta **0000 el 03/11 13:45 por 12,40 EUR en "
    "FERRETERIA EJEMPLO ES."
)


def category_id(api: TestClient, name: str) -> int:
    found = {
        c["name"]: c["id"] for c in api.get("/api/categories").json()["categories"]
    }
    return int(found[name])


def retire(api: TestClient, name: str, into: str) -> Any:
    return api.post(
        f"/api/categories/{category_id(api, name)}/retire",
        json={"merge_into": category_id(api, into)},
    )


def budget(api: TestClient, month: str) -> dict[str, Any]:
    answer: dict[str, Any] = api.get("/api/budget", params={"month": month}).json()
    return answer


def test_merging_moves_movements_and_rules_and_leaves_the_budget_and_pickers(
    api: TestClient, capture: Any
) -> None:
    movement = capture(HOGAR_BILL).json()["movement_id"]
    api.put(f"/api/movements/{movement}/splits", json={"category": "Hogar"})
    api.post("/api/rules", json={"match_text": "FERRETERIA", "category": "Hogar"})
    october = budget(api, "2026-10")["personal"]["budget_cents"]

    answer = retire(api, "Hogar", "Otros")

    assert answer.status_code == 200
    assert answer.json()["summary"] == (
        "Retirada la categoría «Hogar»: sus movimientos y reglas pasan a «Otros»."
    )
    assert (
        api.get(f"/api/movements/{movement}").json()["splits"][0]["category"] == "Otros"
    )
    assert api.get("/api/rules").json()["rules"][0]["category"] == "Otros"
    assert "Hogar" not in [c["category"] for c in budget(api, "2026-11")["categories"]]
    assert "Hogar" not in [
        c["name"] for c in api.get("/api/categories").json()["categories"]
    ]
    assert budget(api, "2026-10")["personal"]["budget_cents"] == october


def test_undoing_a_merge_puts_everything_back(api: TestClient, capture: Any) -> None:
    movement = capture(HOGAR_BILL).json()["movement_id"]
    api.put(f"/api/movements/{movement}/splits", json={"category": "Hogar"})
    api.post("/api/rules", json={"match_text": "FERRETERIA", "category": "Hogar"})
    before = (
        api.get("/api/categories").json(),
        budget(api, "2026-11"),
        api.get("/api/rules").json(),
    )

    change = retire(api, "Hogar", "Otros").json()["change_id"]
    assert api.post(f"/api/changes/{change}/undo").status_code == 200

    assert (
        api.get(f"/api/movements/{movement}").json()["splits"][0]["category"] == "Hogar"
    )
    assert (
        api.get("/api/categories").json(),
        budget(api, "2026-11"),
        api.get("/api/rules").json(),
    ) == before


def test_a_merge_cannot_be_undone_once_a_moved_movement_changed(
    api: TestClient, capture: Any
) -> None:
    movement = capture(HOGAR_BILL).json()["movement_id"]
    api.put(f"/api/movements/{movement}/splits", json={"category": "Hogar"})
    change = retire(api, "Hogar", "Otros").json()["change_id"]
    api.put(f"/api/movements/{movement}/splits", json={"category": "Ocio"})

    assert api.post(f"/api/changes/{change}/undo").status_code == 409


def test_the_fixed_categories_are_neither_retired_nor_merged(api: TestClient) -> None:
    before = (api.get("/api/categories").json(), api.get("/api/changes").json())

    refused = [
        retire(api, "Otros", "Ocio"),
        retire(api, "Otros ingresos", "Nómina"),
        retire(api, "Piso", "Ocio"),
    ]

    assert [r.status_code for r in refused] == [409, 409, 409]
    assert (
        refused[2].json()["detail"]
        == "«Piso» es una categoría fija: no se puede retirar ni fusionar."
    )
    assert (api.get("/api/categories").json(), api.get("/api/changes").json()) == before


def test_a_category_merges_only_into_another_of_its_kind(api: TestClient) -> None:
    assert retire(api, "Hogar", "Nómina").status_code == 409
    assert retire(api, "Hogar", "Hogar").status_code == 404


def test_a_retired_category_cannot_be_retired_or_changed_again(api: TestClient) -> None:
    hogar = category_id(api, "Hogar")
    retire(api, "Hogar", "Otros")

    assert (
        api.patch(f"/api/categories/{hogar}", json={"name": "Casa"}).status_code == 404
    )
    assert (
        api.post(f"/api/categories/{hogar}/retire", json={"merge_into": 1}).status_code
        == 404
    )
