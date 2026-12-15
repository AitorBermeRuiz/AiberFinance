from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from conftest import CARD_PURCHASE
from fastapi.testclient import TestClient
from test_proposing_an_incoming_payment_by_a_rule import inbox, movement

Capture = Callable[..., httpx2.Response]

# CARD_PURCHASE is 12,40 € out of Openbank on 03/11 at 13:45, at SUPERMERCADO EJEMPLO ES.


def enter(api: TestClient, **entry: Any) -> int:
    """A made-up hand entry of the same purchase, typed with "+"; its id."""
    typed = {
        "account": "Openbank",
        "amount_cents": -1240,
        "date": "2026-11-03",
        "memo": "compra del súper",
        "category": "Alimentación",
    } | entry
    answer = api.post("/api/movements", json=typed)
    assert answer.status_code == 200, answer.text
    entered: int = answer.json()["id"]
    return entered


def questions(api: TestClient) -> list[tuple[int, int]]:
    """The inbox's "is it the one you entered?" cards: (notice id, entered id)."""
    return [
        (q["notice"]["id"], q["entered"]["id"])
        for q in api.get("/api/inbox").json()["same_as"]
    ]


def test_a_hand_entry_like_a_notice_already_in_asks_one_question(
    api: TestClient, capture: Capture
) -> None:
    notice = capture(CARD_PURCHASE).json()["movement_id"]

    entered = enter(api)

    assert questions(api) == [(notice, entered)]
    # The card stands for both: neither is a row of its own, and it counts once.
    assert inbox(api) == []
    assert api.get("/api/inbox").json()["count"] == 1


def test_a_notice_like_a_hand_entry_already_in_asks_one_question(
    api: TestClient, capture: Capture
) -> None:
    entered = enter(api, date="2026-11-01")  # typed two days off

    notice = capture(CARD_PURCHASE).json()["movement_id"]

    assert questions(api) == [(notice, entered)]
    assert api.get("/api/inbox").json()["count"] == 1


@pytest.mark.parametrize(
    "entry",
    [
        {"date": "2026-10-30"},  # four days before
        {"date": "2026-11-07"},  # four days after
        {"amount_cents": -1241},
        {"amount_cents": 1240},  # money in
        {"account": "CaixaBank"},
    ],
)
def test_a_hand_entry_that_differs_from_the_notice_asks_nothing(
    api: TestClient, capture: Capture, entry: dict[str, Any]
) -> None:
    capture(CARD_PURCHASE)

    enter(api, category=None, **entry)

    assert questions(api) == []
    assert api.get("/api/inbox").json()["count"] == 2  # two pending movements


def test_the_inbox_count_is_every_thing_to_do(
    api: TestClient, capture: Capture
) -> None:
    capture(CARD_PURCHASE)
    enter(api)
    other = enter(api, amount_cents=-990, category=None)

    answer = api.get("/api/inbox").json()

    assert [m["id"] for m in answer["movements"]] == [other]
    assert answer["count"] == 2  # the question and the pending movement


def test_same_as_joins_them_with_the_notices_data_and_the_owners_choice(
    api: TestClient, capture: Capture
) -> None:
    entered = enter(api, category=None, date="2026-11-04")
    chosen = {"category": "Hogar", "note": "lejía y bayetas"}
    assert api.put(f"/api/movements/{entered}/splits", json=chosen).status_code == 200
    notice = capture(CARD_PURCHASE).json()["movement_id"]

    answer = api.post(f"/api/movements/{notice}/same-as")

    assert answer.status_code == 200, answer.text
    assert answer.json()["summary"] == (
        "Juntado el aviso con compra del súper 12,40 € del 04/11 en Hogar."
    )
    joined = movement(api, entered)
    assert {k: joined[k] for k in ("date", "time", "card", "merchant", "memo")} == {
        "date": "2026-11-03",
        "time": "13:45",
        "card": "Tarjeta de débito",
        "merchant": "SUPERMERCADO EJEMPLO ES",
        "memo": "compra del súper",
    }
    assert (joined["status"], joined["note"], joined["amount_cents"]) == (
        "confirmed",
        "lejía y bayetas",
        -1240,
    )
    assert [s["category"] for s in joined["splits"]] == ["Hogar"]
    assert api.get(f"/api/movements/{notice}").status_code == 404
    assert (questions(api), inbox(api)) == ([], [])
    assert api.get("/api/inbox").json()["count"] == 0


def test_same_as_from_the_hand_entry_joins_them_too(
    api: TestClient, capture: Capture
) -> None:
    notice = capture(CARD_PURCHASE).json()["movement_id"]
    entered = enter(api)

    assert api.post(f"/api/movements/{entered}/same-as").status_code == 200

    assert movement(api, entered)["merchant"] == "SUPERMERCADO EJEMPLO ES"
    assert api.get(f"/api/movements/{notice}").status_code == 404


def test_undoing_same_as_puts_both_back_and_asks_again(
    api: TestClient, capture: Capture
) -> None:
    notice = capture(CARD_PURCHASE).json()["movement_id"]
    entered = enter(api)
    before = (movement(api, notice), movement(api, entered))
    change = api.post(f"/api/movements/{notice}/same-as").json()["change_id"]

    assert api.post(f"/api/changes/{change}/undo").status_code == 200

    assert (movement(api, notice), movement(api, entered)) == before
    assert questions(api) == [(notice, entered)]


def test_undoing_same_as_is_refused_once_the_joined_movement_changed(
    api: TestClient, capture: Capture
) -> None:
    capture(CARD_PURCHASE)
    entered = enter(api)
    change = api.post(f"/api/movements/{entered}/same-as").json()["change_id"]
    api.put(f"/api/movements/{entered}/splits", json={"category": "Hogar"})
    joined = movement(api, entered)

    answer = api.post(f"/api/changes/{change}/undo")

    assert answer.status_code == 409
    assert movement(api, entered) == joined


def test_they_are_two_keeps_both_and_does_not_ask_again(
    api: TestClient, capture: Capture
) -> None:
    notice = capture(CARD_PURCHASE).json()["movement_id"]
    entered = enter(api)
    before = (movement(api, notice), movement(api, entered))

    answer = api.post(f"/api/movements/{notice}/not-same")

    assert answer.status_code == 200, answer.text
    assert answer.json()["summary"] == (
        "Son dos: SUPERMERCADO EJEMPLO ES 12,40 € del 03/11 en Otros y "
        "compra del súper 12,40 € del 03/11 en Alimentación."
    )
    assert (movement(api, notice), movement(api, entered)) == before
    assert questions(api) == []
    assert inbox(api) == [notice]  # still pending, now a row of its own
    assert api.get("/api/inbox").json()["count"] == 1


def test_undoing_they_are_two_asks_again(api: TestClient, capture: Capture) -> None:
    notice = capture(CARD_PURCHASE).json()["movement_id"]
    entered = enter(api)
    change = api.post(f"/api/movements/{entered}/not-same").json()["change_id"]

    assert api.post(f"/api/changes/{change}/undo").status_code == 200

    assert questions(api) == [(notice, entered)]


@pytest.mark.parametrize("answer", ["same-as", "not-same"])
def test_answering_a_movement_with_no_question_is_refused(
    api: TestClient, capture: Capture, answer: str
) -> None:
    notice = capture(CARD_PURCHASE).json()["movement_id"]
    before = movement(api, notice)
    changes = api.get("/api/changes").json()

    refused = api.post(f"/api/movements/{notice}/{answer}")

    assert refused.status_code == 409
    assert refused.json() == {
        "detail": "Ese movimiento no tiene ninguna pregunta de si es el apuntado."
    }
    assert movement(api, notice) == before
    assert api.get("/api/changes").json() == changes


def test_answering_a_movement_that_does_not_exist_is_refused(api: TestClient) -> None:
    assert api.post("/api/movements/424242/same-as").status_code == 404
