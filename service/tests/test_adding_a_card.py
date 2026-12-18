from collections.abc import Callable
from typing import Any

import httpx2
from conftest import CARD_PURCHASE
from fastapi.testclient import TestClient
from stored_text import assert_nowhere

Capture = Callable[..., httpx2.Response]


def openbank(api: TestClient) -> dict[str, Any]:
    account: dict[str, Any] = api.get("/api/accounts").json()["accounts"][0]
    return account


def new_card(api: TestClient, **fields: object) -> httpx2.Response:
    card = {
        "account_id": openbank(api)["id"],
        "kind": "debit",
        "name": "Segunda tarjeta de crédito",
        "last4": "4821",
        "start_date": "2026-11-01",
        "opening_cents": 8647,
    }
    return api.post("/api/cards", json=card | fields)


def test_a_second_debit_card_takes_the_purchase_a_notice_names_by_its_digits(
    api: TestClient, capture: Capture
) -> None:
    added = new_card(api)
    assert added.status_code == 200

    booked = capture(CARD_PURCHASE.replace("**0000", "**4821"))

    movement = api.get(f"/api/movements/{booked.json()['movement_id']}").json()
    assert movement["card"] == "Segunda tarjeta de crédito"
    cards = openbank(api)["cards"]
    assert cards[-1] | {"id": 0} == {
        "id": 0,
        "kind": "debit",
        "name": "Segunda tarjeta de crédito",
        "last4_set": True,
        "start_date": "2026-11-01",
        "opening_cents": 0,
    }


def test_a_second_credit_or_virtual_card_of_an_account_is_refused_and_nothing_is_saved(
    api: TestClient,
) -> None:
    for kind in ("credit", "virtual"):
        answer = new_card(api, kind=kind)

        assert answer.status_code == 409
        assert "solo se pueden emparejar" in answer.json()["detail"]
    assert len(openbank(api)["cards"]) == 3


def test_a_card_can_be_edited_but_not_its_digits_and_the_edit_undone(
    api: TestClient,
) -> None:
    card_id = openbank(api)["cards"][1]["id"]

    changed = api.patch(
        f"/api/cards/{card_id}",
        json={"opening_cents": 9000, "start_date": "2026-11-02"},
    )

    assert changed.status_code == 200
    assert openbank(api)["cards"][1]["opening_cents"] == 9000
    assert api.patch(f"/api/cards/{card_id}", json={"last4": "1111"}).status_code == 422
    assert (
        api.post(f"/api/changes/{changed.json()['change_id']}/undo").status_code == 200
    )
    assert openbank(api)["cards"][1]["opening_cents"] == 12000


def test_last_four_digits_that_are_not_four_digits_are_refused_and_nothing_is_saved(
    api: TestClient,
) -> None:
    for digits in ("123", "12345", "12a4", "١٢٣٤", " 123"):
        answer = new_card(api, last4=digits)

        assert answer.status_code == 422
        assert answer.json() == {
            "detail": "Los últimos dígitos de la tarjeta son cuatro cifras."
        }
    assert len(openbank(api)["cards"]) == 3


def test_digits_another_card_of_the_bank_has_are_refused_without_saying_them(
    api: TestClient,
) -> None:
    answer = new_card(api, last4="0001")

    assert answer.status_code == 409
    assert "0001" not in answer.text


def test_a_card_of_an_account_that_does_not_exist_is_a_404(api: TestClient) -> None:
    assert new_card(api, account_id=999).status_code == 404
    assert api.patch("/api/cards/999", json={"name": "X"}).status_code == 404


def test_no_response_and_no_stored_text_holds_the_digits_of_a_saved_card(
    api: TestClient, store_path: Any
) -> None:
    added = new_card(api)
    card_id = openbank(api)["cards"][-1]["id"]
    edited = api.patch(f"/api/cards/{card_id}", json={"name": "Otra"})
    undone = api.post(f"/api/changes/{edited.json()['change_id']}/undo")
    answers = [
        added,
        edited,
        undone,
        api.get("/api/accounts"),
        api.get("/api/changes"),
        api.get("/api/inbox"),
        api.get("/api/reconciliation", params={"month": "2026-11"}),
        api.get("/api/summary", params={"month": "2026-11"}),
        api.get("/api/statements"),
        api.get("/api/rules"),
        api.get("/api/budget"),
    ]

    assert [a.status_code for a in answers] == [200] * len(answers)
    assert_nowhere("4821", answers, store_path)
    assert api.get("/api/accounts").json()["accounts"][0]["cards"][-1]["last4_set"]


def test_undoing_the_creation_of_a_card_removes_it(api: TestClient) -> None:
    added = new_card(api)

    assert api.post(f"/api/changes/{added.json()['change_id']}/undo").status_code == 200
    assert len(openbank(api)["cards"]) == 3
