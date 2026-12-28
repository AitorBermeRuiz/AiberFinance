from collections.abc import Callable

import httpx2
import pytest
from conftest import BIZUM_NO_MEMO, BIZUM_RECEIVED
from fastapi.testclient import TestClient
from test_proposing_an_incoming_payment import purchase

Capture = Callable[..., httpx2.Response]


def test_marking_half_of_an_expense_says_what_is_owed_and_does_not_confirm_it(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "01/11", "40,10", "RESTAURANTE EJEMPLO ES")

    answer = api.put(
        f"/api/movements/{dinner}/expected-refund", json={"fraction": "1/2"}
    )

    assert answer.status_code == 200
    assert answer.json()["summary"] == (
        "Por cobrar 20,05 € de RESTAURANTE EJEMPLO ES 40,10 € del 01/11 en Otros."
    )
    movement = api.get(f"/api/movements/{dinner}").json()
    assert movement["status"] == "pending"
    assert (movement["expected_refund_cents"], movement["owed_cents"]) == (2005, 2005)


@pytest.mark.parametrize(
    ("fraction", "owed_cents"),
    [("1/2", 618), ("2/3", 823), ("3/4", 926)],  # 617,5, 823,33 and 926,25 cents
)
def test_a_fraction_of_what_the_expense_cost_is_rounded_to_cents(
    api: TestClient, capture: Capture, fraction: str, owed_cents: int
) -> None:
    drinks = purchase(capture, "01/11", "12,35", "BAR EJEMPLO ES")

    api.put(f"/api/movements/{drinks}/expected-refund", json={"fraction": fraction})

    assert api.get(f"/api/movements/{drinks}").json()["owed_cents"] == owed_cents


def test_a_free_amount_can_be_expected_back_up_to_what_the_expense_cost(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "01/11", "40,10", "RESTAURANTE EJEMPLO ES")

    whole = api.put(
        f"/api/movements/{dinner}/expected-refund", json={"amount_cents": 4010}
    )
    more = api.put(
        f"/api/movements/{dinner}/expected-refund", json={"amount_cents": 4011}
    )

    assert whole.json()["summary"] == (
        "Por cobrar 40,10 € de RESTAURANTE EJEMPLO ES 40,10 € del 01/11 en Otros."
    )
    assert (more.status_code, more.json()) == (
        422,
        {"detail": "No puedes esperar más de lo que costó: 40,10 €."},
    )
    assert api.get(f"/api/movements/{dinner}").json()["owed_cents"] == 4010


def test_what_is_owed_goes_down_with_each_refund_and_the_mark_stays_once_collected(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "02/11", "40,10", "RESTAURANTE EJEMPLO ES")
    api.put(f"/api/movements/{dinner}/expected-refund", json={"fraction": "1/2"})

    api.post(
        "/api/movements",
        json={"account": "Efectivo", "amount_cents": 800, "date": "2026-11-04"},
    )
    after_one = api.get(f"/api/movements/{dinner}").json()
    capture(BIZUM_NO_MEMO)  # 25 €: more than the 12,05 € still owed
    collected = api.get(f"/api/movements/{dinner}").json()

    assert (after_one["refunded_cents"], after_one["owed_cents"]) == (800, 1205)
    assert collected["refunded_cents"] == 3300
    assert (collected["expected_refund_cents"], collected["owed_cents"]) == (2005, 0)


def test_the_owner_removes_a_mark_that_will_never_be_collected(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "01/11", "40,10", "RESTAURANTE EJEMPLO ES")
    api.put(f"/api/movements/{dinner}/expected-refund", json={"fraction": "1/2"})

    answer = api.put(f"/api/movements/{dinner}/expected-refund", json={})

    assert answer.json()["summary"] == (
        "Ya no está por cobrar RESTAURANTE EJEMPLO ES 40,10 € del 01/11 en Otros."
    )
    movement = api.get(f"/api/movements/{dinner}").json()
    assert (movement["expected_refund_cents"], movement["owed_cents"]) == (None, None)


def test_removing_a_mark_from_an_expense_that_has_none_is_refused(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "01/11", "40,10", "RESTAURANTE EJEMPLO ES")
    changes = api.get("/api/changes").json()

    answer = api.put(f"/api/movements/{dinner}/expected-refund", json={})

    assert (answer.status_code, answer.json()) == (
        409,
        {"detail": "Ese gasto no está por cobrar."},
    )
    assert api.get("/api/changes").json() == changes


def test_undoing_a_mark_leaves_the_expense_as_it_was_before_it(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "01/11", "40,10", "RESTAURANTE EJEMPLO ES")
    api.post(f"/api/movements/{dinner}/confirm")
    api.put(f"/api/movements/{dinner}/expected-refund", json={"fraction": "1/2"})
    change = api.put(
        f"/api/movements/{dinner}/expected-refund", json={"amount_cents": 1000}
    ).json()

    answer = api.post(f"/api/changes/{change['change_id']}/undo")

    assert answer.json()["summary"] == (
        "Deshecho: Por cobrar 10,00 € de RESTAURANTE EJEMPLO ES 40,10 € del 01/11 en "
        "Otros."
    )
    movement = api.get(f"/api/movements/{dinner}").json()
    assert (movement["status"], movement["owed_cents"]) == ("confirmed", 2005)


def test_only_an_expense_can_be_marked(api: TestClient, capture: Capture) -> None:
    payment = capture(BIZUM_RECEIVED).json()["movement_id"]

    answer = api.put(
        f"/api/movements/{payment}/expected-refund", json={"fraction": "1/2"}
    )

    assert (answer.status_code, answer.json()) == (
        409,
        {"detail": "Solo un gasto puede estar por cobrar."},
    )


@pytest.mark.parametrize(
    "mark",
    [
        {"fraction": "1/3"},  # not one of the three offered
        {"amount_cents": 0},
        {"fraction": "1/2", "amount_cents": 1000},
        {"amount": 1000},
    ],
)
def test_a_mark_that_is_neither_a_fraction_offered_nor_an_amount_is_refused(
    api: TestClient, capture: Capture, mark: dict[str, object]
) -> None:
    dinner = purchase(capture, "01/11", "40,10", "RESTAURANTE EJEMPLO ES")

    answer = api.put(f"/api/movements/{dinner}/expected-refund", json=mark)

    assert answer.status_code == 422
    assert api.get(f"/api/movements/{dinner}").json()["expected_refund_cents"] is None


def test_marking_a_movement_that_does_not_exist_is_refused(api: TestClient) -> None:
    answer = api.put("/api/movements/999/expected-refund", json={"fraction": "1/2"})

    assert (answer.status_code, answer.json()) == (
        404,
        {"detail": "Ese movimiento no existe."},
    )
