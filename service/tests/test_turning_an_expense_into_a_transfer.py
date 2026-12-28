import hashlib
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx2
import pytest
from conftest import TRANSFER_MADE, FakeAI
from fastapi.testclient import TestClient
from test_proposing_an_incoming_payment import purchase
from test_proposing_an_incoming_payment_by_a_rule import (
    bizum,
    inbox,
    income,
    movement,
    refund,
)
from test_reading_the_budget import spent

from aiberfinance.inbox.inbox import turn_into_transfer
from aiberfinance.inbox.schemas import TransferChoice
from aiberfinance.movements.movements import read_movement
from aiberfinance.movements.schemas import Movement
from aiberfinance.store import Store

Capture = Callable[..., httpx2.Response]
SUMMARY = "Traspaso a Efectivo: TIENDA EJEMPLO ES 37,41 € del 03/11 en Otros."


def transfer(api: TestClient, movement_id: int, account: str) -> httpx2.Response:
    return api.put(f"/api/movements/{movement_id}/transfer", json={"account": account})


def side(pair_id: int, other: str, direction: str, made: str) -> dict[str, Any]:
    return {
        "pair_id": pair_id,
        "other_account": other,
        "direction": direction,
        "side": made,
    }


def test_an_expense_becomes_a_transfer_with_its_other_side_created(
    api: TestClient, capture: Capture
) -> None:
    expense = purchase(capture, "03/11", "37,41", "TIENDA EJEMPLO ES")

    answer = transfer(api, expense, "Efectivo")

    assert answer.status_code == 200
    assert answer.json()["summary"] == SUMMARY
    assert api.get("/api/changes").json()["changes"][0]["summary"] == SUMMARY
    captured = movement(api, expense)
    created = movement(api, captured["transfer"]["pair_id"])
    assert captured["splits"] == []
    assert captured["transfer"] == side(created["id"], "Efectivo", "out", "captured")
    assert captured["refunded_cents"] is None
    assert created["transfer"] == side(expense, "Openbank", "in", "created")
    assert created["splits"] == []
    assert (created["account"], created["date"], created["amount_cents"]) == (
        "Efectivo",
        "2026-11-03",
        3741,
    )
    assert created["status"] == captured["status"] == "pending"
    assert inbox(api) == [expense]  # the created side waits with its pair
    assert spent(api, "2026-11")["Otros"] == 0


def test_confirming_a_transfer_confirms_its_created_side_too(
    api: TestClient, capture: Capture
) -> None:
    expense = purchase(capture, "03/11", "37,41", "TIENDA EJEMPLO ES")
    transfer(api, expense, "CaixaBank")
    created = movement(api, expense)["transfer"]["pair_id"]

    answer = api.post(f"/api/movements/{expense}/confirm")

    assert answer.status_code == 200
    assert movement(api, created)["status"] == "confirmed"
    assert api.get("/api/inbox").json()["count"] == 0
    undone = api.post(f"/api/changes/{answer.json()['change_id']}/undo")
    assert undone.status_code == 200
    assert movement(api, created)["status"] == "pending"


def test_turning_a_movement_into_a_transfer_is_refused_when_it_cannot_be(
    api: TestClient, capture: Capture
) -> None:
    expense = purchase(capture, "03/11", "37,41", "TIENDA EJEMPLO ES")
    transfer(api, expense, "Efectivo")
    created = movement(api, expense)["transfer"]["pair_id"]
    other = purchase(capture, "02/11", "8,63", "BAR EJEMPLO ES")
    before = [movement(api, i) for i in (expense, created, other)]
    changes = api.get("/api/changes").json()

    refusals = [
        (transfer(api, 999, "Efectivo"), 404, "Ese movimiento no existe."),
        (
            transfer(api, other, "Banco Ejemplo"),
            422,
            "No hay ninguna cuenta «Banco Ejemplo».",
        ),
        (
            transfer(api, other, "Openbank"),
            422,
            "Un traspaso va a otra cuenta, no a la suya.",
        ),
        (transfer(api, expense, "Efectivo"), 409, "Ese movimiento ya es un traspaso."),
        (transfer(api, created, "CaixaBank"), 409, "Ese movimiento ya es un traspaso."),
    ]

    for answer, status, detail in refusals:
        assert (answer.status_code, answer.json()) == (status, {"detail": detail})
    assert [movement(api, i) for i in (expense, created, other)] == before
    assert api.get("/api/changes").json() == changes


def test_a_transfer_made_is_proposed_in_otros_and_turned_into_a_transfer(
    api: TestClient, capture: Capture
) -> None:
    made = capture(TRANSFER_MADE).json()["movement_id"]
    assert movement(api, made)["splits"][0]["category"] == "Otros"

    answer = transfer(api, made, "CaixaBank")

    assert answer.status_code == 200
    captured = movement(api, made)
    assert captured["splits"] == []
    assert captured["transfer"]["other_account"] == "CaixaBank"
    assert movement(api, captured["transfer"]["pair_id"])["amount_cents"] == 123456
    assert spent(api, "2026-11")["Otros"] == 0


def test_a_correction_that_read_the_expense_before_it_became_a_transfer_removes_its_created_side(
    api: TestClient, capture: Capture, monkeypatch: pytest.MonkeyPatch
) -> None:
    expense = purchase(capture, "03/11", "37,41", "TIENDA EJEMPLO ES")

    def read_then_transfer(store: Store, movement_id: int) -> Movement:
        read = read_movement(store, movement_id)
        monkeypatch.setattr("aiberfinance.inbox.inbox.read_movement", read_movement)
        # The transfer commits between the correction's read and its write.
        turn_into_transfer(
            store, movement_id, TransferChoice(account="Efectivo"), datetime.now(), None
        )
        return read

    monkeypatch.setattr("aiberfinance.inbox.inbox.read_movement", read_then_transfer)

    answer = api.put(f"/api/movements/{expense}/splits", json={"category": "Otros"})

    assert answer.status_code == 200
    corrected = movement(api, expense)
    assert corrected["transfer"] is None
    assert corrected["status"] == "confirmed"
    assert api.get(f"/api/movements/{expense + 1}").status_code == 404
    assert spent(api, "2026-11")["Otros"] == 3741


def test_the_refunds_of_an_expense_turned_into_a_transfer_go_back_to_pending_and_undo_restores_all(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    other = purchase(capture, "02/11", "14,05", "BAR EJEMPLO ES")
    dinner = purchase(capture, "03/11", "25,45", "CENA EJEMPLO ES")
    first = bizum(capture, "12,45", memo="-")
    second = bizum(capture, "9,50", memo="-")
    chosen = api.put(f"/api/movements/{second}/splits", json={"refund_of": dinner})
    assert chosen.status_code == 200
    assert movement(api, first)["splits"] == [refund(1245, dinner)]
    ids = [other, dinner, first, second]
    before = [movement(api, i) for i in ids]
    ai.refund_questions.clear()

    answer = transfer(api, dinner, "CaixaBank")

    assert answer.status_code == 200
    assert [q.amount_cents for q in ai.refund_questions] == [1245, 950]
    assert movement(api, first)["splits"] == [refund(1245, other)]
    assert movement(api, second)["splits"] == [income(950, "Otros ingresos")]
    assert (
        movement(api, first)["status"] == movement(api, second)["status"] == "pending"
    )
    candidates = api.get(
        f"/api/movements/{second}/refund-candidates", params={"q": "CENA"}
    ).json()["candidates"]
    assert candidates == []  # a transfer is not an expense to pay back
    created = movement(api, dinner)["transfer"]["pair_id"]
    assert len(api.get("/api/changes").json()["changes"]) == 2  # one change, besides

    undone = api.post(f"/api/changes/{answer.json()['change_id']}/undo")

    assert undone.status_code == 200
    assert [movement(api, i) for i in ids] == before
    assert api.get(f"/api/movements/{created}").status_code == 404


def test_undoing_a_transfer_is_refused_once_it_was_confirmed_afterwards(
    api: TestClient, capture: Capture
) -> None:
    expense = purchase(capture, "03/11", "37,41", "TIENDA EJEMPLO ES")
    change = transfer(api, expense, "Efectivo").json()["change_id"]
    api.post(f"/api/movements/{expense}/confirm")
    confirmed = movement(api, expense)

    answer = api.post(f"/api/changes/{change}/undo")

    assert answer.status_code == 409
    assert movement(api, expense) == confirmed


def test_a_created_side_is_not_a_payment_waiting_for_a_new_expense(
    api: TestClient, capture: Capture
) -> None:
    expense = purchase(capture, "03/11", "37,41", "TIENDA EJEMPLO ES")
    transfer(api, expense, "Efectivo")
    created = movement(api, movement(api, expense)["transfer"]["pair_id"])

    purchase(capture, "02/11", "52,19", "BAR EJEMPLO ES")

    assert movement(api, created["id"]) == created


def test_a_new_income_rule_leaves_an_incoming_transfer_alone(
    api: TestClient, capture: Capture
) -> None:
    payment = bizum(capture, "41,37")
    assert transfer(api, payment, "Efectivo").status_code == 200
    before = movement(api, payment)

    answer = api.post(
        "/api/rules",
        json={
            "match_text": "Ana López G.",
            "kind": "income",
            "category": "Otros ingresos",
        },
    )

    assert answer.status_code == 200, answer.text
    assert answer.json()["confirmed"] == []
    assert movement(api, payment) == before


@pytest.mark.parametrize("older", ["correct", "delete"])
def test_undoing_an_older_change_never_makes_a_refund_of_a_transfer(
    api: TestClient, capture: Capture, store_path: Path, older: str
) -> None:
    dinner = purchase(capture, "02/11", "58,93", "CENA EJEMPLO ES")
    payment = bizum(capture, "12,71", memo="-")
    assert movement(api, payment)["splits"] == [refund(1271, dinner)]
    if older == "correct":
        answer = api.put(
            f"/api/movements/{payment}/splits", json={"category": "Otros ingresos"}
        )
    else:
        answer = api.delete(f"/api/movements/{payment}")
    assert transfer(api, dinner, "Efectivo").status_code == 200
    stored = hashlib.sha256(store_path.read_bytes()).hexdigest()

    undone = api.post(f"/api/changes/{answer.json()['change_id']}/undo")

    assert undone.status_code == 409
    assert hashlib.sha256(store_path.read_bytes()).hexdigest() == stored
