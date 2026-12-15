from collections.abc import Callable

import httpx2
from fastapi.testclient import TestClient
from test_proposing_a_received_transfer import received
from test_proposing_an_incoming_payment_by_a_rule import inbox, income, movement
from test_turning_an_expense_into_a_transfer import side, transfer

Capture = Callable[..., httpx2.Response]


def test_correcting_a_transfer_to_a_category_removes_its_created_side_undoably(
    api: TestClient, capture: Capture
) -> None:
    payment = received(capture)
    created = movement(api, payment)["transfer"]["pair_id"]
    before = [movement(api, i) for i in (payment, created)]

    answer = api.put(
        f"/api/movements/{payment}/splits", json={"category": "Otros ingresos"}
    )

    assert answer.status_code == 200, answer.text
    summary = (
        "Confirmado Sin contacto 260,00 € del 05/11 en Otros ingresos; deja de ser un "
        "traspaso con CaixaBank."
    )
    assert answer.json()["summary"] == summary
    assert api.get("/api/changes").json()["changes"][0]["summary"] == summary
    corrected = movement(api, payment)
    assert corrected["transfer"] is None
    assert corrected["splits"] == [income(26000, "Otros ingresos")]
    assert corrected["status"] == "confirmed"
    assert api.get(f"/api/movements/{created}").status_code == 404
    assert inbox(api) == []

    undone = api.post(f"/api/changes/{answer.json()['change_id']}/undo")

    assert undone.status_code == 200
    assert [movement(api, i) for i in (payment, created)] == before


def test_correcting_a_transfer_to_another_account_moves_its_created_side_undoably(
    api: TestClient, capture: Capture
) -> None:
    payment = received(capture)
    created = movement(api, payment)["transfer"]["pair_id"]
    before = [movement(api, i) for i in (payment, created)]

    answer = transfer(api, payment, "Efectivo")

    assert answer.status_code == 200, answer.text
    assert answer.json()["summary"] == (
        "Traspaso desde Efectivo: Sin contacto 260,00 € del 05/11 en Traspaso con "
        "CaixaBank."
    )
    moved = movement(api, payment)["transfer"]
    assert moved == side(moved["pair_id"], "Efectivo", "in", "captured")
    other = movement(api, moved["pair_id"])
    assert (other["account"], other["amount_cents"], other["status"]) == (
        "Efectivo",
        -26000,
        "pending",
    )
    assert api.get(f"/api/movements/{created}").status_code == 404
    assert inbox(api) == [payment]

    undone = api.post(f"/api/changes/{answer.json()['change_id']}/undo")

    assert undone.status_code == 200
    assert [movement(api, i) for i in (payment, created)] == before
    assert api.get(f"/api/movements/{moved['pair_id']}").status_code == 404


def test_the_created_side_of_a_transfer_is_not_corrected_alone(
    api: TestClient, capture: Capture
) -> None:
    payment = received(capture)
    created = movement(api, payment)["transfer"]["pair_id"]
    before = [movement(api, i) for i in (payment, created)]
    changes = api.get("/api/changes").json()

    answers = [
        api.put(f"/api/movements/{created}/splits", json={"category": "Otros"}),
        transfer(api, created, "Efectivo"),
        transfer(api, payment, "CaixaBank"),
    ]

    assert [(a.status_code, a.json()) for a in answers] == [
        (
            409,
            {
                "detail": "Ese lado del traspaso lo creó la app: se corrige con su pareja."
            },
        ),
        (409, {"detail": "Ese movimiento ya es un traspaso."}),
        (409, {"detail": "Ese movimiento ya es un traspaso."}),
    ]
    assert [movement(api, i) for i in (payment, created)] == before
    assert api.get("/api/changes").json() == changes
