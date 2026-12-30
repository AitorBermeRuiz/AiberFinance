from collections.abc import Callable

import httpx2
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


def bizum(capture: Capture, memo: str) -> int:
    """A made-up received Bizum of 18,35 € from Ana López G. with that memo; its id."""
    notice = f"Has recibido un Bizum de 18,35  EUR de Ana López G. por {memo}"
    movement_id: int = capture(notice).json()["movement_id"]
    return movement_id


def test_a_memo_naming_a_merchant_proposes_the_refund_of_its_expense(
    api: TestClient, capture: Capture
) -> None:
    coffee = purchase(capture, "01/11", "23,47", "CAFETERIA EJEMPLO ES")
    cinema = purchase(capture, "03/11", "41,13", "CINES EJEMPLO ES")
    answer = api.put(
        f"/api/movements/{cinema}/expected-refund", json={"amount_cents": 2913}
    )
    assert answer.status_code == 200  # 18,35 € fit in it, but the memo comes first

    payment = bizum(capture, "merienda en la Cafetería")

    movement = api.get(f"/api/movements/{payment}").json()
    assert movement["status"] == "pending"
    assert movement["splits"] == [
        {"amount_cents": 1835, "kind": "refund", "category": None, "refund_of": coffee}
    ]
    assert movement["proposal"] == {
        "basis": "memo_merchant",
        "reason": "Reembolso de CAFETERIA EJEMPLO ES del 01/11: el concepto nombra "
        "su comercio.",
        "alternative": None,
    }


def test_a_memo_naming_the_display_name_of_a_merchant_proposes_its_expense(
    api: TestClient, capture: Capture
) -> None:
    answer = api.post(
        "/api/rules",
        json={
            "match_text": "GRUPO HOSTELERO",
            "display_name": "Asador Ejemplo",
            "category": "Ocio",
        },
    )
    assert answer.status_code == 200
    dinner = purchase(capture, "01/11", "52,61", "GRUPO HOSTELERO EJEMPLO ES")
    purchase(capture, "04/11", "33,79", "CINES EJEMPLO ES")  # the latest it fits

    payment = bizum(capture, "cena asador")

    movement = api.get(f"/api/movements/{payment}").json()
    assert movement["splits"][0]["refund_of"] == dinner
    assert movement["proposal"]["basis"] == "memo_merchant"


def test_a_memo_naming_a_merchant_with_no_room_for_it_is_left_without_an_expense(
    api: TestClient, capture: Capture
) -> None:
    purchase(capture, "01/11", "9,87", "BAR EJEMPLO ES")  # 18,35 € do not fit
    purchase(capture, "02/11", "52,61", "RESTAURANTE EJEMPLO ES")

    payment = bizum(capture, "copas bar")

    movement = api.get(f"/api/movements/{payment}").json()
    assert movement["splits"][0]["category"] == "Otros ingresos"
    assert movement["proposal"]["basis"] == "unknown_expense"


def test_the_display_name_of_an_income_rule_names_no_merchant(
    api: TestClient, capture: Capture
) -> None:
    # An income rule's text is a contact and its display name a person: no merchant's.
    answer = api.post(
        "/api/rules",
        json={
            "kind": "income",
            "match_text": "GRUPO HOSTELERO",
            "display_name": "Asador Ejemplo",
            "category": "Rentas",
            "asset": "Piso Ejemplo",
        },
    )
    assert answer.status_code == 200
    purchase(capture, "01/11", "52,61", "GRUPO HOSTELERO EJEMPLO ES")
    purchase(capture, "04/11", "33,79", "CINES EJEMPLO ES")  # the latest

    payment = bizum(capture, "cena asador")

    movement = api.get(f"/api/movements/{payment}").json()
    assert movement["splits"][0]["category"] == "Otros ingresos"
    assert movement["proposal"]["basis"] == "unknown_expense"
