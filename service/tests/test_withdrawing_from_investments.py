from collections.abc import Callable

import httpx2
from conftest import TRANSFER_MADE
from fastapi.testclient import TestClient
from test_proposing_a_received_transfer import received
from test_proposing_an_incoming_payment_by_a_rule import inbox, movement
from test_reading_the_budget import spent
from test_turning_an_expense_into_a_transfer import side, transfer

Capture = Callable[..., httpx2.Response]


def test_a_withdrawal_from_investments_above_what_was_put_in_is_a_whole_transfer(
    api: TestClient, capture: Capture
) -> None:
    put_in = capture(TRANSFER_MADE).json()["movement_id"]  # 1.234,56 €
    assert transfer(api, put_in, "Inversiones").status_code == 200
    withdrawal = received(capture, "1.537,40")

    answer = transfer(api, withdrawal, "Inversiones")

    assert answer.status_code == 200, answer.text
    captured = movement(api, withdrawal)
    created = movement(api, captured["transfer"]["pair_id"])
    assert captured["splits"] == created["splits"] == []
    assert captured["transfer"] == side(created["id"], "Inversiones", "in", "captured")
    assert (created["account"], created["amount_cents"]) == ("Inversiones", -153740)
    assert inbox(api) == [put_in, withdrawal]
    assert all(cents == 0 for cents in spent(api, "2026-11").values())
