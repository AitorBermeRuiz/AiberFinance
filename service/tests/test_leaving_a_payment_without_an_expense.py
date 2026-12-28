"""When nothing says which expense a payment pays back, none is chosen for it: only a
payment that says nothing gets a guess, and only among the expenses of the last days."""

from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from conftest import FakeAI
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]
# Bizums arrive on 05/11 at 13:00.


def purchase(
    capture: Capture, day: str, amount: str, merchant: str, time: str = "13:45"
) -> int:
    """A made-up card purchase notice on day ('03/11') for amount ('12,40'); its id."""
    notice = (
        f"Openbank info: pago con tu tarjeta **0000 el {day} {time} por {amount} EUR "
        f"en {merchant}."
    )
    movement_id: int = capture(notice).json()["movement_id"]
    return movement_id


def bizum(capture: Capture, memo: str) -> int:
    """A made-up received Bizum of 18,35 € from Ana López G.; '-' is no memo. Its id."""
    notice = f"Has recibido un Bizum de 18,35  EUR de Ana López G. por {memo}"
    movement_id: int = capture(notice).json()["movement_id"]
    return movement_id


def refund_from(capture: Capture, merchant: str) -> int:
    """A made-up card refund of 18,35 € on 04/11 from that shop; its id."""
    notice = (
        "Openbank info: devolución en tu tarjeta **0000 el 04/11 18:15 por 18,35 EUR "
        f"de {merchant}."
    )
    movement_id: int = capture(notice).json()["movement_id"]
    return movement_id


def movement(api: TestClient, movement_id: int) -> dict[str, Any]:
    found: dict[str, Any] = api.get(f"/api/movements/{movement_id}").json()
    return found


INCOME = [
    {
        "amount_cents": 1835,
        "kind": "income",
        "category": "Otros ingresos",
        "refund_of": None,
    }
]


@pytest.mark.parametrize("ai_fails", [False, True], ids=["does-not-know", "no-answer"])
def test_a_memo_that_names_no_expense_leaves_the_payment_without_one(
    api: TestClient, capture: Capture, ai: FakeAI, ai_fails: bool
) -> None:
    petrol = purchase(capture, "05/11", "52,61", "GASOLINERA EJEMPLO ES", "09:10")
    ai.fails = ai_fails

    payment = bizum(capture, "luz")

    found = movement(api, payment)
    assert found["status"] == "pending"
    assert found["splits"] == INCOME
    unanswered = "La IA no ha respondido. " if ai_fails else ""
    assert found["proposal"] == {
        "basis": "unknown_expense",
        "reason": f"{unanswered}No sé qué gasto devuelve: mientras no lo elijas, cuenta "
        "en Otros ingresos.",
        "alternative": None,
    }
    expense = movement(api, petrol)
    assert (expense["refunded_cents"], expense["remaining_cents"]) == (0, 5261)


def test_a_payment_with_no_memo_is_guessed_to_pay_back_the_latest_expense_it_fits(
    api: TestClient, capture: Capture
) -> None:
    cinema = purchase(capture, "02/11", "41,13", "CINES EJEMPLO ES")  # 3 days before
    purchase(capture, "04/11", "9,87", "BAR EJEMPLO ES")  # 18,35 € do not fit

    payment = bizum(capture, "-")

    found = movement(api, payment)
    assert found["status"] == "pending"
    assert found["splits"][0]["refund_of"] == cinema
    assert found["proposal"] == {
        "basis": "search",
        "reason": "Reembolso de CINES EJEMPLO ES del 02/11: es una suposición, por ser "
        "el gasto más reciente donde cabe.",
        "alternative": None,
    }


def test_a_payment_with_no_memo_is_not_guessed_to_pay_back_an_older_expense(
    api: TestClient, capture: Capture
) -> None:
    insurance = purchase(capture, "01/11", "41,13", "SEGUROS EJEMPLO ES")  # 4 days

    payment = bizum(capture, "-")

    found = movement(api, payment)
    assert found["splits"] == INCOME
    assert found["proposal"]["basis"] == "unknown_expense"
    assert movement(api, insurance)["remaining_cents"] == 4113


def test_a_refund_from_a_shop_finds_its_purchase_among_later_ones(
    api: TestClient, capture: Capture
) -> None:
    shoes = purchase(capture, "10/10", "59,90", "ZAPATERIA EJEMPLO MADRID ES")
    purchase(capture, "04/11", "41,13", "CINES EJEMPLO ES")  # the latest it fits

    payment = refund_from(capture, "ZAPATERIA EJEMPLO ES")

    found = movement(api, payment)
    assert found["status"] == "pending"
    assert found["splits"][0]["refund_of"] == shoes
    assert found["proposal"] == {
        "basis": "same_merchant",
        "reason": "Reembolso de ZAPATERIA EJEMPLO MADRID ES del 10/10: es el último "
        "gasto en ese comercio donde cabe.",
        "alternative": None,
    }


def test_a_refund_from_a_shop_with_no_purchase_there_is_left_without_an_expense(
    api: TestClient, capture: Capture
) -> None:
    purchase(capture, "04/11", "41,13", "CINES EJEMPLO ES")

    payment = refund_from(capture, "ZAPATERIA EJEMPLO ES")

    found = movement(api, payment)
    assert found["splits"] == INCOME
    assert found["proposal"]["basis"] == "unknown_expense"


def test_a_refund_from_a_shop_with_no_purchase_there_is_not_split_among_others(
    api: TestClient, capture: Capture
) -> None:
    purchase(capture, "04/11", "12,00", "RESTAURANTE EJEMPLO ES", "14:00")
    purchase(capture, "04/11", "11,00", "RESTAURANTE EJEMPLO DOS ES", "15:00")
    purchase(capture, "10/10", "41,13", "CINES EJEMPLO ES")  # has room for it

    payment = refund_from(capture, "ZAPATERIA EJEMPLO ES")

    found = movement(api, payment)
    assert found["splits"] == INCOME
    assert found["proposal"]["basis"] == "unknown_expense"


def test_a_refund_from_a_shop_never_pays_an_expected_refund_of_another(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "03/11", "41,13", "RESTAURANTE EJEMPLO ES")
    marked = api.put(
        f"/api/movements/{dinner}/expected-refund", json={"amount_cents": 2000}
    )
    assert marked.status_code == 200, marked.text

    payment = refund_from(capture, "ZAPATERIA EJEMPLO ES")

    found = movement(api, payment)
    assert found["splits"] == INCOME
    assert found["proposal"]["basis"] == "unknown_expense"


@pytest.mark.parametrize(("day", "is_split"), [("02/11", True), ("01/11", False)])
def test_a_payment_with_no_memo_is_split_only_among_recent_expenses(
    api: TestClient, capture: Capture, day: str, is_split: bool
) -> None:
    purchase(capture, day, "12,00", "RESTAURANTE EJEMPLO ES", "14:00")
    purchase(capture, day, "11,00", "RESTAURANTE EJEMPLO DOS ES", "15:00")
    purchase(capture, "10/10", "41,13", "CINES EJEMPLO ES")  # has room for it

    found = movement(api, bizum(capture, "-"))

    assert found["proposal"]["basis"] == ("series" if is_split else "unknown_expense")
    assert (len(found["splits"]) == 2) is is_split


def test_a_payment_without_an_expense_is_searched_again_when_its_expense_arrives(
    api: TestClient, capture: Capture
) -> None:
    purchase(capture, "04/11", "52,61", "GASOLINERA EJEMPLO ES")
    payment = bizum(capture, "cine")
    assert movement(api, payment)["proposal"]["basis"] == "unknown_expense"

    cinema = purchase(capture, "06/10", "41,13", "CINES EJEMPLO ES")  # 30 days

    found = movement(api, payment)
    assert found["splits"][0]["refund_of"] == cinema
    assert found["proposal"]["basis"] == "memo_merchant"
