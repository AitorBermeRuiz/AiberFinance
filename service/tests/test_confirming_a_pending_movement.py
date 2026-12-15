from collections.abc import Callable

import httpx2
import pytest
from conftest import BIZUM_RECEIVED, CARD_PURCHASE, TRANSFER_MADE, TRANSFER_RECEIVED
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
    assert api.get("/api/inbox").json() == {"count": 0, "movements": [], "same_as": []}


@pytest.mark.parametrize(
    ("raw_text", "summary"),
    [
        (
            BIZUM_RECEIVED,
            "Confirmado Ana López G. 25,00 € del 05/11 en Otros ingresos.",
        ),
        # A transfer says neither who nor what.
        (
            TRANSFER_RECEIVED,
            "Confirmado Sin contacto 260,00 € del 05/11 en Traspaso con CaixaBank.",
        ),
        (
            TRANSFER_MADE,
            "Confirmado Sin comercio 1.234,56 € del 02/11 en Otros.",
        ),
    ],
)
def test_the_summary_names_the_contact_of_incoming_money(
    api: TestClient, capture: Capture, raw_text: str, summary: str
) -> None:
    movement_id = capture(raw_text).json()["movement_id"]

    answer = api.post(f"/api/movements/{movement_id}/confirm")

    assert answer.json()["summary"] == summary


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
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    api.post(f"/api/movements/{movement_id}/confirm")

    answer = api.post(f"/api/movements/{movement_id}/confirm")

    assert answer.status_code == 409
    assert answer.json() == {"detail": "Ese movimiento ya está confirmado."}
    assert len(api.get("/api/changes").json()["changes"]) == 1


def test_confirming_a_movement_that_does_not_exist_is_refused(
    api: TestClient,
) -> None:
    answer = api.post("/api/movements/999/confirm")

    assert answer.status_code == 404
    assert answer.json() == {"detail": "Ese movimiento no existe."}
