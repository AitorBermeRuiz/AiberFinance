from collections.abc import Callable

import httpx2
import pytest
from conftest import TRANSFER_RECEIVED
from fastapi.testclient import TestClient
from test_proposing_an_incoming_payment import expect_back, purchase
from test_proposing_an_incoming_payment_by_a_rule import inbox, movement, refund
from test_reading_the_budget import spent
from test_turning_an_expense_into_a_transfer import side

Capture = Callable[..., httpx2.Response]


def received(capture: Capture, amount: str = "260,00") -> int:
    """A made-up Openbank notice of a transfer received today, with no sender; its
    id."""
    movement_id: int = capture(TRANSFER_RECEIVED.replace("260,00", amount)).json()[
        "movement_id"
    ]
    return movement_id


def test_a_received_transfer_with_no_sender_is_a_pending_transfer_from_the_other_bank(
    api: TestClient, capture: Capture
) -> None:
    payment = received(capture)

    captured = movement(api, payment)
    created = movement(api, captured["transfer"]["pair_id"])
    assert captured["splits"] == created["splits"] == []
    assert captured["transfer"] == side(created["id"], "CaixaBank", "in", "captured")
    assert created["transfer"] == side(payment, "Openbank", "out", "created")
    assert (created["account"], created["date"], created["amount_cents"]) == (
        "CaixaBank",
        "2026-11-05",
        -26000,
    )
    assert captured["status"] == created["status"] == "pending"
    assert captured["proposal"] == {
        "basis": "received_transfer",
        "reason": "Una transferencia recibida sin remitente se propone como traspaso "
        "desde CaixaBank.",
        "alternative": None,
    }
    assert api.get("/api/inbox").json()["count"] == 1
    assert inbox(api) == [payment]
    assert all(cents == 0 for cents in spent(api, "2026-11").values())


def test_a_received_transfer_that_equals_what_an_expected_refund_still_owes_pays_it_back(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "03/11", "520,00", "CENA EJEMPLO ES")
    expect_back(api, dinner, 26000)

    payment = received(capture)

    assert movement(api, payment)["transfer"] is None
    assert movement(api, payment)["splits"] == [refund(26000, dinner)]
    assert movement(api, payment)["proposal"]["basis"] == "expected_exact"


@pytest.mark.parametrize("expected_cents", [30000, 20000])
def test_a_received_transfer_is_a_transfer_unless_it_equals_what_is_still_owed(
    api: TestClient, capture: Capture, expected_cents: int
) -> None:
    dinner = purchase(capture, "03/11", "520,00", "CENA EJEMPLO ES")
    expect_back(api, dinner, expected_cents)

    payment = received(capture)

    assert movement(api, payment)["transfer"]["other_account"] == "CaixaBank"
    assert movement(api, dinner)["refunded_cents"] == 0
