from collections.abc import Callable

import httpx2
import pytest
from conftest import BIZUM_RECEIVED, CARD_PURCHASE
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]


def spent(api: TestClient) -> dict[str, int]:
    budget = api.get("/api/budget", params={"month": "2026-11"}).json()
    return {row["category"]: row["spent_cents"] for row in budget["categories"]}


def test_correcting_the_category_of_a_pending_expense_confirms_it(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    answer = api.put(
        f"/api/movements/{movement_id}/splits", json={"category": "Alimentación"}
    )

    assert answer.status_code == 200
    assert isinstance(answer.json()["change_id"], int)
    assert answer.json()["summary"] == (
        "Confirmado SUPERMERCADO EJEMPLO ES 12,40 € del 03/11 en Alimentación."
    )
    assert api.get("/api/inbox").json() == {"count": 0, "movements": []}
    assert spent(api)["Alimentación"] == 1240
    assert spent(api)["Otros"] == 0


def test_the_note_is_kept_on_the_movement_without_long_numbers(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    api.put(
        f"/api/movements/{movement_id}/splits",
        json={"category": "Ocio", "note": "Regalo  pagado con 4000 1234 5678 9010"},
    )

    movement = api.get(f"/api/movements/{movement_id}").json()
    assert movement["status"] == "confirmed"
    assert movement["note"] == "Regalo pagado con"
    assert movement["splits"] == [
        {"amount_cents": 1240, "kind": "expense", "category": "Ocio", "refund_of": None}
    ]


def test_an_empty_note_is_no_note(api: TestClient, capture: Capture) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    api.put(
        f"/api/movements/{movement_id}/splits", json={"category": "Ocio", "note": "  "}
    )

    assert api.get(f"/api/movements/{movement_id}").json()["note"] is None


def test_undoing_a_correction_returns_the_expense_to_the_inbox_as_proposed(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    change_id = api.put(
        f"/api/movements/{movement_id}/splits",
        json={"category": "Ocio", "note": "Cumpleaños"},
    ).json()["change_id"]

    answer = api.post(f"/api/changes/{change_id}/undo")

    assert answer.status_code == 200
    movement = api.get(f"/api/movements/{movement_id}").json()
    assert (movement["status"], movement["note"]) == ("pending", None)
    assert movement["splits"] == [
        {
            "amount_cents": 1240,
            "kind": "expense",
            "category": "Otros",
            "refund_of": None,
        }
    ]
    assert spent(api)["Ocio"] == 0


@pytest.mark.parametrize("category", ["No existe", "Otros ingresos"])
def test_a_category_that_is_not_an_expense_category_is_refused(
    api: TestClient, capture: Capture, category: str
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    answer = api.put(
        f"/api/movements/{movement_id}/splits", json={"category": category}
    )

    assert answer.status_code == 422
    assert answer.json() == {
        "detail": f"No hay ninguna categoría de gasto «{category}»."
    }
    assert api.get("/api/inbox").json()["count"] == 1
    assert api.get("/api/changes").json() == {"changes": []}


def test_the_category_of_incoming_money_is_not_changed_here(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(BIZUM_RECEIVED).json()["movement_id"]

    answer = api.put(f"/api/movements/{movement_id}/splits", json={"category": "Ocio"})

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "Solo se puede cambiar la categoría de un gasto."
    }


def test_correcting_a_movement_that_does_not_exist_is_refused(
    api: TestClient,
) -> None:
    answer = api.put("/api/movements/999/splits", json={"category": "Ocio"})

    assert answer.status_code == 404
    assert answer.json() == {"detail": "Ese movimiento no existe."}


def test_a_confirmed_expense_can_be_corrected_too(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    api.post(f"/api/movements/{movement_id}/confirm")

    answer = api.put(f"/api/movements/{movement_id}/splits", json={"category": "Hogar"})

    assert answer.status_code == 200
    assert spent(api)["Hogar"] == 1240
