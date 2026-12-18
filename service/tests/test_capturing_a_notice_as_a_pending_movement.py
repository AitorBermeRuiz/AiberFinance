from collections.abc import Callable

import httpx2
import pytest
from conftest import (
    BIZUM_PURCHASE,
    BIZUM_RECEIVED,
    CAIXABANK_TRANSFER,
    CARD_PURCHASE,
    TRANSFER_MADE,
)
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]
PROPOSED_IN_OTROS = {
    "basis": "fallback",
    "reason": "No se parece a nada confirmado: va a Otros.",
    "alternative": None,
}
PROPOSED_IN_OTROS_INGRESOS = {
    "basis": "fallback",
    "reason": "Ningún gasto de los últimos 30 días tiene sitio para él: va a Otros "
    "ingresos.",
    "alternative": None,
}


def test_a_card_purchase_notice_becomes_a_pending_expense_in_otros(
    api: TestClient, capture: Capture
) -> None:
    answer = capture(CARD_PURCHASE)

    assert answer.status_code == 200
    assert answer.json()["status"] == "created"
    inbox = api.get("/api/inbox").json()
    assert inbox["count"] == 1
    assert inbox["movements"] == [
        {
            "id": answer.json()["movement_id"],
            "account": "Openbank",
            "card": "Tarjeta de débito",
            "date": "2026-11-03",
            "time": "13:45",
            "amount_cents": -1240,
            "merchant": "SUPERMERCADO EJEMPLO ES",
            "contact": None,
            "memo": None,
            "status": "pending",
            "note": None,
            "transfer": None,
            "splits": [
                {
                    "amount_cents": 1240,
                    "kind": "expense",
                    "category": "Otros",
                    "refund_of": None,
                }
            ],
            "proposal": PROPOSED_IN_OTROS,
            "refunded_cents": 0,
            "remaining_cents": 1240,
            "expected_refund_cents": None,
            "owed_cents": None,
            "reconciled": False,
            "recurring": False,
            "display_name": None,
            "notice_amount_cents": None,
        }
    ]


def test_a_received_bizum_becomes_a_pending_income_in_otros_ingresos(
    api: TestClient, capture: Capture
) -> None:
    answer = capture(BIZUM_RECEIVED)

    assert answer.json()["status"] == "created"
    assert api.get("/api/inbox").json()["movements"] == [
        {
            "id": answer.json()["movement_id"],
            "account": "Openbank",
            "card": None,
            "date": "2026-11-05",  # no date in the text: the day it arrived
            "time": "13:00",
            "amount_cents": 2500,
            "merchant": None,
            "contact": "Ana López G.",
            "memo": "Cena",
            "status": "pending",
            "note": None,
            "transfer": None,
            "splits": [
                {
                    "amount_cents": 2500,
                    "kind": "income",
                    "category": "Otros ingresos",
                    "refund_of": None,
                }
            ],
            "proposal": PROPOSED_IN_OTROS_INGRESOS,
            "refunded_cents": None,
            "remaining_cents": None,
            "expected_refund_cents": None,
            "owed_cents": None,
            "reconciled": False,
            "recurring": False,
            "display_name": None,
            "notice_amount_cents": None,
        }
    ]


@pytest.mark.parametrize(
    ("raw_text", "movement"),
    [
        (
            BIZUM_PURCHASE,
            {
                "date": "2026-11-05",
                "time": "13:00",
                "amount_cents": -4735,
                "merchant": "TIENDA EJEMPLO S.L",
                "contact": None,
                "splits": [
                    {
                        "amount_cents": 4735,
                        "kind": "expense",
                        "category": "Otros",
                        "refund_of": None,
                    }
                ],
                "proposal": PROPOSED_IN_OTROS,
                "refunded_cents": 0,
                "remaining_cents": 4735,
                "expected_refund_cents": None,
                "owed_cents": None,
                "reconciled": False,
                "recurring": False,
                "display_name": None,
                "notice_amount_cents": None,
            },
        ),
        (
            TRANSFER_MADE,
            {
                "date": "2026-11-02",
                "time": "16:40",
                "amount_cents": -123456,
                "merchant": None,
                "contact": None,
                "splits": [
                    {
                        "amount_cents": 123456,
                        "kind": "expense",
                        "category": "Otros",
                        "refund_of": None,
                    }
                ],
                "proposal": PROPOSED_IN_OTROS,
                "refunded_cents": 0,
                "remaining_cents": 123456,
                "expected_refund_cents": None,
                "owed_cents": None,
                "reconciled": False,
                "recurring": False,
                "display_name": None,
                "notice_amount_cents": None,
            },
        ),
    ],
)
def test_every_other_openbank_movement_is_pending_in_the_openbank_account(
    api: TestClient, capture: Capture, raw_text: str, movement: dict[str, object]
) -> None:
    answer = capture(raw_text)

    assert answer.json()["status"] == "created"
    assert api.get("/api/inbox").json()["movements"] == [
        {
            "id": answer.json()["movement_id"],
            "account": "Openbank",
            "card": None,
            "memo": None,
            "status": "pending",
            "note": None,
            "transfer": None,
            **movement,
        }
    ]


def test_a_caixabank_transfer_alert_becomes_a_pending_expense_in_the_caixabank_account(
    api: TestClient, capture: Capture
) -> None:
    answer = capture(CAIXABANK_TRANSFER, "caixabank")

    assert answer.status_code == 200
    assert answer.json()["status"] == "created"
    [movement] = api.get("/api/inbox").json()["movements"]
    assert movement == {
        "id": answer.json()["movement_id"],
        "account": "CaixaBank",
        "card": None,
        "date": "2026-11-05",
        "time": "13:00",  # it writes no time: the one it arrived at
        "amount_cents": -26000,
        "merchant": None,
        # Who made it, as the email says: the owner.
        "contact": "ANA LOPEZ GARCIA",
        "memo": "ahorro casa",
        "status": "pending",
        "note": None,
        "transfer": None,
        "splits": [
            {
                "amount_cents": 26000,
                "kind": "expense",
                "category": "Otros",
                "refund_of": None,
            }
        ],
        "proposal": PROPOSED_IN_OTROS,
        "refunded_cents": 0,
        "remaining_cents": 26000,
        "expected_refund_cents": None,
        "owed_cents": None,
        "reconciled": False,
        "recurring": False,
        "display_name": None,
        "notice_amount_cents": None,
    }
