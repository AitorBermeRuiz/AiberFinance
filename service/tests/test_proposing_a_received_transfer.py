from collections.abc import Callable

import httpx2
import pytest
from conftest import TRANSFER_RECEIVED
from fastapi.testclient import TestClient
from test_proposing_an_incoming_payment import expect_back, purchase
from test_proposing_an_incoming_payment_by_a_rule import bizum, inbox, movement, refund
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


def paying_back_an_expected_refund(
    api: TestClient, capture: Capture
) -> tuple[int, int]:
    """A made-up dinner expected back in part, and a received transfer with no sender
    equal to what it is still owed, proposed as its refund: (dinner, payment)."""
    dinner = purchase(capture, "03/11", "520,00", "CENA EJEMPLO ES")
    expect_back(api, dinner, 26000)
    payment = received(capture)
    assert movement(api, payment)["splits"] == [refund(26000, dinner)]
    return dinner, payment


def is_a_pending_transfer_from_caixabank(api: TestClient, payment: int) -> None:
    captured = movement(api, payment)
    created = movement(api, captured["transfer"]["pair_id"])
    assert captured["transfer"] == side(created["id"], "CaixaBank", "in", "captured")
    assert (created["account"], created["amount_cents"], created["status"]) == (
        "CaixaBank",
        -26000,
        "pending",
    )
    assert captured["splits"] == []
    assert captured["status"] == "pending"
    assert captured["proposal"]["basis"] == "received_transfer"


def test_a_received_transfer_whose_expected_refund_is_deleted_becomes_a_transfer(
    api: TestClient, capture: Capture
) -> None:
    dinner, payment = paying_back_an_expected_refund(api, capture)
    before = movement(api, payment)

    answer = api.delete(f"/api/movements/{dinner}")

    assert answer.status_code == 200, answer.text
    is_a_pending_transfer_from_caixabank(api, payment)
    created = movement(api, payment)["transfer"]["pair_id"]

    assert (
        api.post(f"/api/changes/{answer.json()['change_id']}/undo").status_code == 200
    )

    assert movement(api, payment) == before
    assert movement(api, dinner)["refunded_cents"] == 26000
    assert api.get(f"/api/movements/{created}").status_code == 404


def test_a_received_transfer_whose_expected_refund_another_payment_claims_becomes_a_transfer(
    api: TestClient, capture: Capture
) -> None:
    dinner, payment = paying_back_an_expected_refund(api, capture)
    # More than the dinner has left besides the transfer: it does not take it alone.
    ana = bizum(capture, "307,41", "Ana López G.")
    before = {m: movement(api, m) for m in (dinner, payment, ana)}
    assert before[payment]["splits"] == [refund(26000, dinner)]

    answer = api.put(f"/api/movements/{ana}/splits", json={"refund_of": dinner})

    assert answer.status_code == 200, answer.text
    assert movement(api, ana)["splits"] == [refund(30741, dinner)]
    is_a_pending_transfer_from_caixabank(api, payment)
    created = movement(api, payment)["transfer"]["pair_id"]

    assert (
        api.post(f"/api/changes/{answer.json()['change_id']}/undo").status_code == 200
    )

    assert {m: movement(api, m) for m in before} == before
    assert api.get(f"/api/movements/{created}").status_code == 404
