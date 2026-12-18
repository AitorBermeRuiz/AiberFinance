"""A movement's detail: the statement line joined to it and the refunds it received."""

from collections.abc import Callable

import httpx2
from conftest import CARD_PURCHASE, card_purchase_line, openbank_account_file, upload
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]


def test_the_detail_of_a_joined_movement_shows_its_statement_line(
    api: TestClient, capture: Capture
) -> None:
    purchase = capture(CARD_PURCHASE).json()["movement_id"]
    line = card_purchase_line("03/11/2026", "SUPERMERCADO EJEMPLO", "-12,40", "987,60")
    upload(api, ("extracto.xls", openbank_account_file(line)))

    detail = api.get(f"/api/movements/{purchase}").json()

    assert detail["reconciled"] is True
    assert detail["statement_line"] == {
        "text": "Apple pay: COMPRA EN SUPERMERCADO EJEMPLO, CON LA TARJETA : "
        "EL 2026-11-03",
        "booking_date": "2026-11-05",
        "value_date": "2026-11-05",
    }


def test_a_movement_no_line_has_joined_has_no_statement_line(
    api: TestClient, capture: Capture
) -> None:
    purchase = capture(CARD_PURCHASE).json()["movement_id"]

    assert api.get(f"/api/movements/{purchase}").json()["statement_line"] is None


def test_the_detail_of_a_refunded_expense_shows_the_refund_and_what_is_still_counted(
    api: TestClient, capture: Capture
) -> None:
    dinner = capture(
        CARD_PURCHASE.replace("12,40", "51,08").replace(
            "SUPERMERCADO EJEMPLO ES", "RESTAURANTE EJEMPLO ES"
        )
    ).json()["movement_id"]
    refund = api.post(
        "/api/movements",
        json={"account": "Efectivo", "amount_cents": 1420, "date": "2026-11-04"},
    ).json()["id"]

    detail = api.get(f"/api/movements/{dinner}").json()

    assert detail["refunds"] == [
        {
            "movement_id": refund,
            "date": "2026-11-04",
            "amount_cents": 1420,
            "who": None,
        }
    ]
    assert (detail["refunded_cents"], detail["remaining_cents"]) == (1420, 3688)
