from collections.abc import Callable

import httpx2
from conftest import BIZUM_NO_MEMO, BIZUM_RECEIVED
from fastapi.testclient import TestClient
from test_proposing_an_incoming_payment import purchase

Capture = Callable[..., httpx2.Response]


def spent(api: TestClient) -> dict[str, int]:
    budget = api.get("/api/budget", params={"month": "2026-11"}).json()
    return {row["category"]: row["spent_cents"] for row in budget["categories"]}


def test_confirming_a_proposed_refund_keeps_it_and_can_be_undone(
    api: TestClient, capture: Capture
) -> None:
    purchase(capture, "02/11", "40,10", "RESTAURANTE EJEMPLO ES")
    payment = capture(BIZUM_NO_MEMO).json()["movement_id"]

    answer = api.post(f"/api/movements/{payment}/confirm")

    assert answer.json()["summary"] == (
        "Confirmado Ana López G. 25,00 € del 05/11 en Reembolso."
    )
    assert api.get(f"/api/movements/{payment}").json()["status"] == "confirmed"
    api.post(f"/api/changes/{answer.json()['change_id']}/undo")
    assert api.get(f"/api/movements/{payment}").json()["status"] == "pending"


def test_a_refund_corrected_to_another_expense_moves_there_and_confirms(
    api: TestClient, capture: Capture
) -> None:
    groceries = purchase(capture, "02/11", "35,00", "SUPERMERCADO EJEMPLO ES")
    dinner = purchase(capture, "03/11", "40,10", "RESTAURANTE EJEMPLO ES")
    payment = capture(BIZUM_RECEIVED).json()["movement_id"]

    answer = api.put(f"/api/movements/{payment}/splits", json={"refund_of": groceries})

    assert answer.status_code == 200
    assert answer.json()["summary"] == (
        "Confirmado Ana López G. 25,00 € del 05/11 en Reembolso."
    )
    movement = api.get(f"/api/movements/{payment}").json()
    assert movement["status"] == "confirmed"
    assert movement["splits"] == [
        {
            "amount_cents": 2500,
            "kind": "refund",
            "category": None,
            "refund_of": groceries,
        }
    ]
    assert api.get(f"/api/movements/{dinner}").json()["remaining_cents"] == 4010
    assert api.get(f"/api/movements/{groceries}").json()["remaining_cents"] == 1000


def test_a_refund_corrected_to_income_stops_lowering_its_expense(
    api: TestClient, capture: Capture
) -> None:
    purchase(capture, "03/11", "40,10", "RESTAURANTE EJEMPLO ES")
    payment = capture(BIZUM_RECEIVED).json()["movement_id"]

    api.put(f"/api/movements/{payment}/splits", json={"category": "Otros ingresos"})

    movement = api.get(f"/api/movements/{payment}").json()
    assert (movement["status"], movement["splits"]) == (
        "confirmed",
        [
            {
                "amount_cents": 2500,
                "kind": "income",
                "category": "Otros ingresos",
                "refund_of": None,
            }
        ],
    )
    assert spent(api)["Otros"] == 4010


def test_undoing_a_correction_puts_the_proposed_refund_back(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "03/11", "40,10", "RESTAURANTE EJEMPLO ES")
    payment = capture(BIZUM_NO_MEMO).json()["movement_id"]
    before = api.get(f"/api/movements/{payment}").json()
    change_id = api.put(
        f"/api/movements/{payment}/splits", json={"category": "Otros ingresos"}
    ).json()["change_id"]

    api.post(f"/api/changes/{change_id}/undo")

    assert api.get(f"/api/movements/{payment}").json() == before
    assert api.get(f"/api/movements/{dinner}").json()["remaining_cents"] == 1510


def test_an_expense_without_room_for_the_payment_is_refused(
    api: TestClient, capture: Capture
) -> None:
    coffee = purchase(capture, "02/11", "10,00", "BAR EJEMPLO ES")
    purchase(capture, "03/11", "40,10", "RESTAURANTE EJEMPLO ES")
    payment = capture(BIZUM_RECEIVED).json()["movement_id"]

    answer = api.put(f"/api/movements/{payment}/splits", json={"refund_of": coffee})

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "A ese gasto le quedan 10,00 € por devolver: no cabe un reembolso "
        "de 25,00 €."
    }
    assert api.get(f"/api/movements/{payment}").json()["status"] == "pending"


def test_a_refund_of_something_that_is_not_an_expense_is_refused(
    api: TestClient, capture: Capture
) -> None:
    other = capture(BIZUM_RECEIVED).json()["movement_id"]
    payment = capture(BIZUM_RECEIVED).json()["movement_id"]

    answers = [
        api.put(f"/api/movements/{payment}/splits", json={"refund_of": other}),
        api.put(f"/api/movements/{payment}/splits", json={"refund_of": 999}),
    ]

    assert [a.status_code for a in answers] == [422, 422]
    assert answers[0].json() == {"detail": "No hay ningún gasto con ese número."}


def test_an_expense_cannot_be_made_a_refund(api: TestClient, capture: Capture) -> None:
    dinner = purchase(capture, "03/11", "40,10", "RESTAURANTE EJEMPLO ES")
    coffee = purchase(capture, "04/11", "6,00", "BAR EJEMPLO ES")

    answer = api.put(f"/api/movements/{coffee}/splits", json={"refund_of": dinner})

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "Solo una entrada de dinero puede ser un reembolso."
    }


def test_an_incoming_payment_takes_only_an_income_category(
    api: TestClient, capture: Capture
) -> None:
    payment = capture(BIZUM_RECEIVED).json()["movement_id"]

    answer = api.put(f"/api/movements/{payment}/splits", json={"category": "Ocio"})

    assert answer.status_code == 422
    assert answer.json() == {"detail": "No hay ninguna categoría de ingreso «Ocio»."}


def test_a_choice_names_a_category_or_an_expense_but_not_both(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "03/11", "40,10", "RESTAURANTE EJEMPLO ES")
    payment = capture(BIZUM_RECEIVED).json()["movement_id"]

    answers = [
        api.put(f"/api/movements/{payment}/splits", json=body)
        for body in ({}, {"category": "Otros ingresos", "refund_of": dinner})
    ]

    assert [a.status_code for a in answers] == [422, 422]
