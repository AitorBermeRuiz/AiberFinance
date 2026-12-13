from collections.abc import Callable

import httpx2
from conftest import BIZUM_RECEIVED, CARD_PURCHASE
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]
SUMMARY = "Borrado SUPERMERCADO EJEMPLO ES 12,40 € del 03/11 en Otros."


def test_a_deleted_movement_is_gone_and_stops_counting(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    answer = api.delete(f"/api/movements/{movement_id}")

    assert answer.status_code == 200
    assert answer.json()["summary"] == SUMMARY
    assert api.get(f"/api/movements/{movement_id}").status_code == 404
    assert api.get("/api/inbox").json()["count"] == 0
    spent = api.get("/api/budget", params={"month": "2026-11"}).json()["categories"]
    assert {"category": "Otros", "spent_cents": 0} in spent
    assert api.get("/api/changes").json()["changes"][0]["summary"] == SUMMARY


def test_undoing_a_delete_puts_the_movement_back_as_it_was(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    before = api.get(f"/api/movements/{movement_id}").json()
    change_id = api.delete(f"/api/movements/{movement_id}").json()["change_id"]

    answer = api.post(f"/api/changes/{change_id}/undo")

    assert answer.status_code == 200
    assert answer.json()["summary"] == f"Deshecho: {SUMMARY}"
    assert api.get(f"/api/movements/{movement_id}").json() == before
    assert before["proposal"] is not None  # the proposal's reason comes back too


def test_undoing_a_delete_leaves_a_movement_captured_afterwards(
    api: TestClient, capture: Capture
) -> None:
    deleted = capture(CARD_PURCHASE).json()["movement_id"]
    change_id = api.delete(f"/api/movements/{deleted}").json()["change_id"]
    later = capture(CARD_PURCHASE.replace("12,40", "5,00")).json()["movement_id"]

    api.post(f"/api/changes/{change_id}/undo")

    inbox = api.get("/api/inbox").json()["movements"]
    assert later != deleted  # a deleted id is never handed out again
    assert sorted((m["id"], m["amount_cents"]) for m in inbox) == [
        (deleted, -1240),
        (later, -500),
    ]


def test_a_change_before_the_delete_cannot_be_undone_after_it(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    confirm = api.post(f"/api/movements/{movement_id}/confirm").json()["change_id"]
    api.delete(f"/api/movements/{movement_id}")

    answer = api.post(f"/api/changes/{confirm}/undo")

    assert answer.status_code == 409
    assert api.get(f"/api/movements/{movement_id}").status_code == 404


def test_deleting_a_movement_that_does_not_exist_is_refused(api: TestClient) -> None:
    answer = api.delete("/api/movements/999")

    assert answer.status_code == 404
    assert answer.json() == {"detail": "Ese movimiento no existe."}


def test_an_expense_with_a_refund_cannot_be_deleted(
    api: TestClient, capture: Capture
) -> None:
    dinner = capture(CARD_PURCHASE.replace("12,40", "40,10")).json()["movement_id"]
    capture(BIZUM_RECEIVED)  # proposed as its refund

    answer = api.delete(f"/api/movements/{dinner}")

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "No se puede borrar un gasto con reembolsos: pasa antes esos "
        "reembolsos a otro gasto o a ingreso."
    }
    assert api.get(f"/api/movements/{dinner}").status_code == 200


def test_undoing_a_delete_gives_back_the_expense_a_refund_was_proposed_for(
    api: TestClient, capture: Capture
) -> None:
    dinner = capture(CARD_PURCHASE.replace("12,40", "40,10")).json()["movement_id"]
    payment = capture(BIZUM_RECEIVED).json()["movement_id"]
    api.put(f"/api/movements/{payment}/splits", json={"category": "Otros ingresos"})
    proposed = api.get(f"/api/movements/{payment}").json()["proposal"]
    change_id = api.delete(f"/api/movements/{dinner}").json()["change_id"]
    assert api.get(f"/api/movements/{payment}").json()["proposal"] == {
        "basis": "search",
        "reason": "Se propuso como reembolso de un gasto que ya no existe.",
        "alternative": None,
    }

    api.post(f"/api/changes/{change_id}/undo")

    assert api.get(f"/api/movements/{payment}").json()["proposal"] == proposed
