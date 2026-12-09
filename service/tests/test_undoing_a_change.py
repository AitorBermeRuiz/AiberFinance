from collections.abc import Callable

import httpx2
from conftest import CARD_PURCHASE
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]
SUMMARY = "Confirmado SUPERMERCADO EJEMPLO ES 12,40 € del 03/11 en Otros."


def test_undoing_a_confirm_returns_the_movement_to_the_inbox(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    change_id = api.post(f"/api/movements/{movement_id}/confirm").json()["change_id"]

    answer = api.post(f"/api/changes/{change_id}/undo")

    assert answer.status_code == 200
    assert answer.json()["change_id"] not in (None, change_id)
    assert answer.json()["summary"] == f"Deshecho: {SUMMARY}"
    inbox = api.get("/api/inbox").json()
    assert [m["id"] for m in inbox["movements"]] == [movement_id]
    assert inbox["movements"][0]["splits"] == [
        {
            "amount_cents": 1240,
            "kind": "expense",
            "category": "Otros",
            "refund_of": None,
        }
    ]


def test_undoing_a_change_twice_is_refused_with_a_spanish_sentence(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    change_id = api.post(f"/api/movements/{movement_id}/confirm").json()["change_id"]
    api.post(f"/api/changes/{change_id}/undo")

    answer = api.post(f"/api/changes/{change_id}/undo")

    assert answer.status_code == 409
    assert answer.json() == {"detail": "Ese cambio ya está deshecho."}


def test_undo_is_refused_when_the_movement_was_changed_afterwards(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    first = api.post(f"/api/movements/{movement_id}/confirm").json()["change_id"]
    undo = api.post(f"/api/changes/{first}/undo").json()["change_id"]
    api.post(f"/api/movements/{movement_id}/confirm")  # confirmed again, after the undo

    answer = api.post(f"/api/changes/{undo}/undo")

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": (
            "No se puede deshacer: el movimiento ha cambiado después de ese cambio."
        )
    }
    assert api.get("/api/inbox").json()["count"] == 0  # the newer confirm is kept


def test_an_undo_cannot_be_undone(api: TestClient, capture: Capture) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    confirm = api.post(f"/api/movements/{movement_id}/confirm").json()["change_id"]
    undo = api.post(f"/api/changes/{confirm}/undo").json()["change_id"]

    answer = api.post(f"/api/changes/{undo}/undo")

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "Un «Deshecho» no se puede deshacer: vuelve a hacer el cambio."
    }
    assert api.get("/api/inbox").json()["count"] == 1  # still pending


def test_a_later_change_to_another_movement_does_not_block_undo(
    api: TestClient, capture: Capture
) -> None:
    first = capture(CARD_PURCHASE).json()["movement_id"]
    second = capture(CARD_PURCHASE.replace("12,40", "5,00")).json()["movement_id"]
    change_id = api.post(f"/api/movements/{first}/confirm").json()["change_id"]
    api.post(f"/api/movements/{second}/confirm")

    answer = api.post(f"/api/changes/{change_id}/undo")

    assert answer.status_code == 200
    assert [m["id"] for m in api.get("/api/inbox").json()["movements"]] == [first]


def test_undoing_a_change_that_does_not_exist_is_refused(api: TestClient) -> None:
    answer = api.post("/api/changes/999/undo")

    assert answer.status_code == 404
    assert answer.json() == {"detail": "Ese cambio no existe."}


def test_the_recent_changes_come_newest_first_saying_which_were_undone(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    confirm = api.post(f"/api/movements/{movement_id}/confirm").json()["change_id"]
    undo = api.post(f"/api/changes/{confirm}/undo").json()["change_id"]

    answer = api.get("/api/changes")

    assert answer.status_code == 200
    assert answer.json() == {
        "changes": [
            {
                "id": undo,
                "changed_at": "2026-11-05 13:00",
                "summary": f"Deshecho: {SUMMARY}",
                "undone": False,
                "is_undo": True,
            },
            {
                "id": confirm,
                "changed_at": "2026-11-05 13:00",
                "summary": SUMMARY,
                "undone": True,
                "is_undo": False,
            },
        ]
    }
