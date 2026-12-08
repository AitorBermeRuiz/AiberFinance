import json
import sqlite3
from collections.abc import Callable
from pathlib import Path

import httpx2
from conftest import CARD_PURCHASE
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]


def test_confirming_a_pending_expense_takes_it_out_of_the_inbox(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    answer = api.post(f"/api/movements/{movement_id}/confirm")

    assert answer.status_code == 200
    assert isinstance(answer.json()["change_id"], int)
    assert answer.json()["summary"] == (
        "Confirmado SUPERMERCADO EJEMPLO ES 12,40 € del 03/11 en Otros."
    )
    assert api.get("/api/inbox").json() == {"count": 0, "movements": []}


def test_the_summary_writes_thousands_with_a_dot(
    api: TestClient, capture: Capture
) -> None:
    notice = CARD_PURCHASE.replace("12,40", "1.234,56")
    movement_id = capture(notice).json()["movement_id"]

    answer = api.post(f"/api/movements/{movement_id}/confirm")

    assert answer.json()["summary"] == (
        "Confirmado SUPERMERCADO EJEMPLO ES 1.234,56 € del 03/11 en Otros."
    )


def test_confirming_a_movement_twice_is_refused_with_a_spanish_sentence(
    api: TestClient, capture: Capture, store_path: Path
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    api.post(f"/api/movements/{movement_id}/confirm")

    answer = api.post(f"/api/movements/{movement_id}/confirm")

    assert answer.status_code == 409
    assert answer.json() == {"detail": "Ese movimiento ya está confirmado."}
    with sqlite3.connect(store_path) as connection:
        assert connection.execute("SELECT count(*) FROM change_log").fetchone() == (1,)


def test_confirming_a_movement_that_does_not_exist_is_refused(
    api: TestClient,
) -> None:
    answer = api.post("/api/movements/999/confirm")

    assert answer.status_code == 404
    assert answer.json() == {"detail": "Ese movimiento no existe."}


# No operation reads the change log until undo arrives, so this test looks in the store.
def test_the_change_log_keeps_the_movement_as_it_was_for_undo(
    api: TestClient, capture: Capture, store_path: Path
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    change_id = api.post(f"/api/movements/{movement_id}/confirm").json()["change_id"]

    with sqlite3.connect(store_path) as connection:
        action, changed_at, before_json, undone_at = connection.execute(
            "SELECT action, changed_at, before_json, undone_at FROM change_log "
            "WHERE id = ?",
            (change_id,),
        ).fetchone()
    assert (action, changed_at, undone_at) == ("confirm", "2026-11-05 13:00", None)
    (before,) = json.loads(before_json)["movement"]
    assert before["id"] == movement_id
    assert before["status"] == "pending"
    assert before["amount_cents"] == -1240
