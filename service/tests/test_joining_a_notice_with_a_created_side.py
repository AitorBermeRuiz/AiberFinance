from collections.abc import Callable

import httpx2
from conftest import BIZUM_RECEIVED, CAIXABANK_TRANSFER, TRANSFER_RECEIVED
from fastapi.testclient import TestClient
from test_proposing_an_incoming_payment_by_a_rule import inbox, movement
from test_turning_an_expense_into_a_transfer import side, transfer

Capture = Callable[..., httpx2.Response]


def sent_from_caixabank(api: TestClient, cents: int) -> tuple[int, int]:
    """A made-up transfer the owner typed out of CaixaBank yesterday and marked as one
    to Openbank: (its id, the id of the side created in Openbank)."""
    sent = api.post(
        "/api/movements",
        json={"account": "CaixaBank", "amount_cents": -cents, "date": "2026-11-04"},
    ).json()["id"]
    assert transfer(api, sent, "Openbank").status_code == 200
    return sent, movement(api, sent)["transfer"]["pair_id"]


def test_the_notice_of_the_real_side_joins_the_created_side(
    api: TestClient, capture: Capture
) -> None:
    sent, created = sent_from_caixabank(api, 26000)

    answer = capture(TRANSFER_RECEIVED)

    assert answer.json() == {"status": "created", "movement_id": created}
    joined = movement(api, created)
    assert joined["transfer"] == side(sent, "CaixaBank", "in", "captured")
    assert (joined["account"], joined["date"], joined["time"]) == (
        "Openbank",
        "2026-11-05",
        "13:00",
    )
    assert (joined["amount_cents"], joined["status"], joined["splits"]) == (
        26000,
        "pending",
        [],
    )
    assert api.get("/api/inbox").json()["count"] == 1
    assert inbox(api) == [sent]


def test_undoing_the_transfer_is_refused_once_its_real_side_has_joined(
    api: TestClient, capture: Capture
) -> None:
    sent, created = sent_from_caixabank(api, 26000)
    change = api.get("/api/changes").json()["changes"][0]["id"]
    capture(TRANSFER_RECEIVED)
    joined = movement(api, created)

    answer = api.post(f"/api/changes/{change}/undo")

    assert answer.status_code == 409
    assert movement(api, created) == joined


def test_a_notice_of_another_amount_is_a_movement_of_its_own(
    api: TestClient, capture: Capture
) -> None:
    sent, created = sent_from_caixabank(api, 25000)
    before = movement(api, created)

    answer = capture(TRANSFER_RECEIVED)

    assert answer.json()["movement_id"] not in (sent, created)
    assert movement(api, created) == before


def test_a_notice_that_names_someone_never_joins_a_created_side(
    api: TestClient, capture: Capture
) -> None:
    sent, created = sent_from_caixabank(api, 2500)
    before = movement(api, created)

    answer = capture(BIZUM_RECEIVED)

    bizum = answer.json()["movement_id"]
    assert bizum not in (sent, created)
    assert movement(api, bizum)["contact"] == "Ana López G."
    assert movement(api, created) == before


def test_a_caixabank_transfer_alert_joins_the_side_an_openbank_notice_created(
    api: TestClient, capture: Capture
) -> None:
    # The Openbank notice comes first: a transfer from CaixaBank, its side created.
    received = capture(TRANSFER_RECEIVED).json()["movement_id"]
    created = movement(api, received)["transfer"]["pair_id"]

    # It names someone and has a memo, yet it is the real side of a transfer.
    answer = capture(CAIXABANK_TRANSFER, "caixabank")

    assert answer.json() == {"status": "created", "movement_id": created}
    joined = movement(api, created)
    assert joined["transfer"] == side(received, "Openbank", "out", "captured")
    assert (joined["account"], joined["date"], joined["amount_cents"]) == (
        "CaixaBank",
        "2026-11-05",
        -26000,
    )
    assert (joined["contact"], joined["memo"]) == ("ANA LOPEZ GARCIA", "ahorro casa")
    assert inbox(api) == [received]
