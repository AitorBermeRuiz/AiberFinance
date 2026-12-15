from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from conftest import BIZUM_RECEIVED, CARD_PURCHASE
from fastapi.testclient import TestClient
from test_proposing_an_incoming_payment_by_a_rule import inbox, movement

Capture = Callable[..., httpx2.Response]
NO_QUESTION = "Ese movimiento no tiene ninguna pregunta de si es el apuntado."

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


def answering(
    api: TestClient, answer: str, notice: int, entered: int
) -> httpx2.Response:
    """POST same-as or not-same for the question of that notice and hand entry."""
    return api.post(f"/api/movements/{notice}/{answer}", json={"entered": entered})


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

    answer = answering(api, "same-as", notice, entered)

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


def test_an_answer_to_a_question_no_longer_asked_is_refused(
    api: TestClient, capture: Capture
) -> None:
    notice = capture(CARD_PURCHASE).json()["movement_id"]
    first, second = enter(api), enter(api)
    seen = (movement(api, notice), movement(api, first), movement(api, second))
    # Another tab says they are two: the notice is now asked about with the second.
    answering(api, "not-same", notice, first)
    assert questions(api) == [(notice, second)]
    changes = api.get("/api/changes").json()

    refused = answering(api, "same-as", notice, first)  # the card this tab still shows

    assert refused.status_code == 409
    assert refused.json() == {"detail": NO_QUESTION}
    assert (movement(api, notice), movement(api, first), movement(api, second)) == seen
    assert api.get("/api/changes").json() == changes


def test_undoing_same_as_puts_both_back_and_asks_again(
    api: TestClient, capture: Capture
) -> None:
    notice = capture(CARD_PURCHASE).json()["movement_id"]
    entered = enter(api)
    before = (movement(api, notice), movement(api, entered))
    change = answering(api, "same-as", notice, entered).json()["change_id"]

    assert api.post(f"/api/changes/{change}/undo").status_code == 200

    assert (movement(api, notice), movement(api, entered)) == before
    assert questions(api) == [(notice, entered)]


def test_undoing_same_as_is_refused_once_the_joined_movement_changed(
    api: TestClient, capture: Capture
) -> None:
    notice = capture(CARD_PURCHASE).json()["movement_id"]
    entered = enter(api)
    change = answering(api, "same-as", notice, entered).json()["change_id"]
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

    answer = answering(api, "not-same", notice, entered)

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
    change = answering(api, "not-same", notice, entered).json()["change_id"]

    assert api.post(f"/api/changes/{change}/undo").status_code == 200

    assert questions(api) == [(notice, entered)]


@pytest.mark.parametrize("answer", ["same-as", "not-same"])
def test_answering_a_movement_with_no_question_is_refused(
    api: TestClient, capture: Capture, answer: str
) -> None:
    notice = capture(CARD_PURCHASE).json()["movement_id"]
    other = enter(api, amount_cents=-990)
    before = (movement(api, notice), movement(api, other))
    changes = api.get("/api/changes").json()

    refused = answering(api, answer, notice, other)

    assert refused.status_code == 409
    assert refused.json() == {"detail": NO_QUESTION}
    assert (movement(api, notice), movement(api, other)) == before
    assert api.get("/api/changes").json() == changes


def test_answering_a_movement_that_does_not_exist_is_refused(api: TestClient) -> None:
    assert answering(api, "same-as", 424242, 424243).status_code == 404


def refund(api: TestClient, expense: int, cents: int) -> int:
    """A made-up confirmed payment that pays back cents of the expense; its id."""
    payment = enter(api, amount_cents=cents, category="Otros ingresos")
    answer = api.put(f"/api/movements/{payment}/splits", json={"refund_of": expense})
    assert answer.status_code == 200, answer.text
    return payment


def test_same_as_moves_the_notices_refunds_to_the_entry_and_undo_back(
    api: TestClient, capture: Capture
) -> None:
    notice = capture(CARD_PURCHASE).json()["movement_id"]
    entered = enter(api)
    payment = refund(api, notice, 500)
    before = movement(api, payment)
    change = answering(api, "same-as", notice, entered).json()["change_id"]

    assert movement(api, payment)["splits"][0]["refund_of"] == entered
    assert movement(api, entered)["remaining_cents"] == 740

    assert api.post(f"/api/changes/{change}/undo").status_code == 200
    assert movement(api, payment) == before


@pytest.mark.parametrize("later", ["correct", "delete"])
def test_undoing_same_as_is_refused_once_a_refund_it_moved_changed(
    api: TestClient, capture: Capture, later: str
) -> None:
    notice = capture(CARD_PURCHASE).json()["movement_id"]
    entered = enter(api)
    payment = refund(api, notice, 500)
    change = answering(api, "same-as", notice, entered).json()["change_id"]
    if later == "correct":
        changed = api.put(
            f"/api/movements/{payment}/splits", json={"category": "Otros ingresos"}
        )
    else:
        changed = api.delete(f"/api/movements/{payment}")
    assert changed.status_code == 200, changed.text
    joined, changes = movement(api, entered), api.get("/api/changes").json()

    answer = api.post(f"/api/changes/{change}/undo")

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "No se puede deshacer: el movimiento ha cambiado después de ese "
        "cambio."
    }
    assert movement(api, entered) == joined
    assert api.get("/api/changes").json() == changes


def test_same_as_that_would_refund_more_than_the_expense_cost_is_refused(
    api: TestClient, capture: Capture
) -> None:
    notice = capture(CARD_PURCHASE).json()["movement_id"]
    entered = enter(api)
    refund(api, notice, 800)
    refund(api, entered, 800)
    before = (movement(api, notice), movement(api, entered))
    changes = api.get("/api/changes").json()

    refused = answering(api, "same-as", notice, entered)

    assert refused.status_code == 409
    assert refused.json() == {
        "detail": "No se pueden juntar: sus reembolsos pagarían más de lo que costó."
    }
    assert (movement(api, notice), movement(api, entered)) == before
    assert api.get("/api/changes").json() == changes


def test_same_as_joins_money_in_too(api: TestClient, capture: Capture) -> None:
    notice = capture(BIZUM_RECEIVED).json()["movement_id"]  # 25,00 € in, on 05/11
    entered = enter(
        api,
        amount_cents=2500,
        date="2026-11-05",
        memo="cena con Ana",
        category="Otros ingresos",
    )
    assert questions(api) == [(notice, entered)]

    answer = answering(api, "same-as", notice, entered)

    assert answer.status_code == 200, answer.text
    assert movement(api, entered)["contact"] == "Ana López G."
    assert api.get(f"/api/movements/{notice}").status_code == 404
