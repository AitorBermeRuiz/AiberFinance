from collections.abc import Callable

import httpx2
from conftest import BIZUM_RECEIVED, CARD_REFUND
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]


def purchase(capture: Capture, day: str, amount: str, merchant: str) -> int:
    """A made-up card purchase notice on day ('03/11') for amount ('12,40'); its id."""
    notice = (
        f"Openbank info: pago con tu tarjeta **0000 el {day} 13:45 por {amount} EUR "
        f"en {merchant}."
    )
    movement_id: int = capture(notice).json()["movement_id"]
    return movement_id


def test_a_received_bizum_is_proposed_as_the_refund_of_the_latest_expense_it_fits(
    api: TestClient, capture: Capture
) -> None:
    purchase(capture, "31/10", "60,00", "CINES EJEMPLO ES")  # fits, but older
    dinner = purchase(capture, "01/11", "40,00", "RESTAURANTE EJEMPLO ES")
    purchase(capture, "04/11", "10,00", "BAR EJEMPLO ES")  # the latest: 25 € do not fit

    payment = capture(BIZUM_RECEIVED).json()["movement_id"]

    movement = api.get(f"/api/movements/{payment}").json()
    assert movement["status"] == "pending"
    assert movement["splits"] == [
        {"amount_cents": 2500, "kind": "refund", "category": None, "refund_of": dinner}
    ]
    assert movement["proposal"] == {
        "basis": "search",
        "reason": "Reembolso de RESTAURANTE EJEMPLO ES del 01/11: el gasto más "
        "reciente de los últimos 30 días donde cabe.",
    }


INCOME_IN_OTROS_INGRESOS = {
    "basis": "fallback",
    "reason": "Ningún gasto de los últimos 30 días tiene sitio para él: va a Otros "
    "ingresos.",
}


def test_with_no_expense_where_it_fits_it_is_proposed_as_income_saying_why(
    api: TestClient, capture: Capture
) -> None:
    purchase(capture, "05/10", "90,00", "MUEBLES EJEMPLO ES")  # 31 days before
    purchase(capture, "04/11", "24,99", "BAR EJEMPLO ES")  # one cent short
    purchase(capture, "06/11", "30,00", "CINES EJEMPLO ES")  # after the payment

    payment = capture(BIZUM_RECEIVED).json()["movement_id"]

    movement = api.get(f"/api/movements/{payment}").json()
    assert movement["splits"] == [
        {
            "amount_cents": 2500,
            "kind": "income",
            "category": "Otros ingresos",
            "refund_of": None,
        }
    ]
    assert movement["proposal"] == INCOME_IN_OTROS_INGRESOS


def test_an_expense_30_days_before_and_one_of_exactly_the_amount_are_candidates(
    api: TestClient, capture: Capture
) -> None:
    oldest = purchase(capture, "06/10", "90,00", "MUEBLES EJEMPLO ES")
    exact = purchase(capture, "04/11", "25,00", "BAR EJEMPLO ES")

    first = capture(BIZUM_RECEIVED).json()["movement_id"]
    second = capture(BIZUM_RECEIVED).json()["movement_id"]

    refunds = [
        api.get(f"/api/movements/{payment}").json()["splits"][0]["refund_of"]
        for payment in (first, second)
    ]
    assert refunds == [exact, oldest]


def test_a_pending_refund_already_counts_against_what_its_expense_has_left(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "01/11", "40,00", "RESTAURANTE EJEMPLO ES")

    first = capture(BIZUM_RECEIVED).json()["movement_id"]
    second = capture(BIZUM_RECEIVED).json()["movement_id"]

    assert api.get(f"/api/movements/{first}").json()["splits"][0]["refund_of"] == dinner
    assert api.get(f"/api/movements/{second}").json()["proposal"] == (
        INCOME_IN_OTROS_INGRESOS
    )
    expense = api.get(f"/api/movements/{dinner}").json()
    assert (expense["refunded_cents"], expense["remaining_cents"]) == (2500, 1500)


def test_cash_received_with_plus_goes_through_the_same_search(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "01/11", "40,00", "RESTAURANTE EJEMPLO ES")

    movement = api.post(
        "/api/movements",
        json={
            "account": "Efectivo",
            "amount_cents": 2000,
            "date": "2026-11-04",
            "memo": "Me devuelve Ana",
        },
    ).json()

    assert movement["status"] == "pending"
    assert movement["splits"] == [
        {"amount_cents": 2000, "kind": "refund", "category": None, "refund_of": dinner}
    ]
    assert movement["proposal"]["basis"] == "search"


def test_a_refund_from_a_merchant_is_proposed_like_one_from_a_contact(
    api: TestClient, capture: Capture
) -> None:
    shoes = purchase(capture, "02/11", "59,90", "ZAPATERIA EJEMPLO ES")

    answer = capture(CARD_REFUND)

    movement = api.get(f"/api/movements/{answer.json()['movement_id']}").json()
    assert (movement["card"], movement["merchant"], movement["amount_cents"]) == (
        "Tarjeta de débito",
        "ZAPATERIA EJEMPLO ES",
        5990,
    )
    assert movement["splits"] == [
        {"amount_cents": 5990, "kind": "refund", "category": None, "refund_of": shoes}
    ]
