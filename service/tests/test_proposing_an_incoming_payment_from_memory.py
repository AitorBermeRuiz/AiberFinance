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


def bizum(capture: Capture, amount: str, contact: str) -> int:
    """A made-up received Bizum of amount ('18,35') from contact; its id."""
    notice = f"Has recibido un Bizum de {amount}  EUR de {contact} por Gracias"
    movement_id: int = capture(notice).json()["movement_id"]
    return movement_id


def test_a_contact_paying_the_same_again_refunds_the_same_merchant(
    api: TestClient, capture: Capture
) -> None:
    earlier = purchase(capture, "20/10", "47,93", "RESTAURANTE EJEMPLO ES")
    first = bizum(capture, "18,35", "Ana López G.")
    api.put(f"/api/movements/{first}/splits", json={"refund_of": earlier})
    dinner = purchase(capture, "02/11", "47,93", "RESTAURANTE EJEMPLO ES")
    cinema = purchase(capture, "04/11", "41,13", "CINES EJEMPLO ES")
    answer = api.put(
        f"/api/movements/{cinema}/expected-refund", json={"amount_cents": 2913}
    )
    assert answer.status_code == 200  # 18,35 € fit in it, but memory comes first

    again = bizum(capture, "18,35", "Ana López G.")
    other_amount = bizum(capture, "18,36", "Ana López G.")

    movement = api.get(f"/api/movements/{again}").json()
    assert movement["status"] == "pending"
    assert movement["splits"] == [
        {"amount_cents": 1835, "kind": "refund", "category": None, "refund_of": dinner}
    ]
    assert movement["proposal"] == {
        "basis": "contact_memory",
        "reason": "Reembolso de RESTAURANTE EJEMPLO ES del 02/11: la última vez que "
        "te pagó este importe fue un reembolso en ese comercio.",
        "alternative": None,
    }
    other = api.get(f"/api/movements/{other_amount}").json()
    assert other["splits"][0]["refund_of"] == cinema


def test_a_contact_paying_the_same_again_is_proposed_in_the_same_income_category(
    api: TestClient, capture: Capture
) -> None:
    first = bizum(capture, "31,47", "Luis Pérez M.")
    api.put(
        f"/api/movements/{first}/splits",
        json={"category": "Rentas", "asset": "Piso Ejemplo"},
    )
    purchase(capture, "04/11", "41,13", "CINES EJEMPLO ES")  # 31,47 € fit in it

    again = bizum(capture, "31,47", "Luis Pérez M.")
    someone_else = bizum(capture, "31,47", "Ana López G.")

    movement = api.get(f"/api/movements/{again}").json()
    assert movement["status"] == "pending"
    assert movement["splits"] == [
        {
            "amount_cents": 3147,
            "kind": "income",
            "category": "Rentas",
            "refund_of": None,
        }
    ]
    assert movement["proposal"] == {
        "basis": "contact_memory",
        "reason": "La última vez que te pagó este importe fue Rentas.",
        "alternative": None,
    }
    other = api.get(f"/api/movements/{someone_else}").json()
    assert other["proposal"]["basis"] == "unknown_expense"
