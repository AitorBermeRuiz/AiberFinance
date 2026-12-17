from collections.abc import Callable
from pathlib import Path

import httpx2
from conftest import (
    CAIXABANK_TRANSFER,
    CARD_PURCHASE,
    TRANSFER_MADE,
    TRANSFER_RECEIVED,
)
from fastapi.testclient import TestClient
from stored_text import assert_nowhere

Capture = Callable[..., httpx2.Response]


def test_no_response_and_no_stored_text_holds_the_last_four_digits(
    api: TestClient, capture: Capture, store_path: Path
) -> None:
    created = capture(CARD_PURCHASE)
    # The transfers carry the account's last four digits.
    transfers = [capture(TRANSFER_MADE), capture(TRANSFER_RECEIVED)]
    answers = [
        created,
        *transfers,
        capture(CARD_PURCHASE + " " + "x" * 100_000),  # too long: refused with a 422
        api.get("/api/inbox"),
        # The accounts answer carries figures, 150000 among them; test_adding_a_card
        # looks for a card's digits in it.
        # Its summary and the change log's copy of the movement are scanned too.
        api.post(f"/api/movements/{created.json()['movement_id']}/confirm"),
    ]

    assert [a.status_code for a in answers] == [200, 200, 200, 422, 200, 200]
    assert [t.json()["status"] for t in transfers] == ["created", "created"]
    assert_nowhere("0000", answers, store_path)


def test_no_response_and_no_stored_text_holds_the_account_digits_of_an_email(
    api: TestClient, capture: Capture, store_path: Path
) -> None:
    created = capture(CAIXABANK_TRANSFER, "caixabank")
    answers = [
        created,
        api.get("/api/inbox"),
        api.post(f"/api/movements/{created.json()['movement_id']}/confirm"),
    ]

    assert [a.status_code for a in answers] == [200, 200, 200]
    assert created.json()["status"] == "created"
    assert_nowhere("987", answers, store_path)


def test_a_long_number_in_a_notice_is_cut_before_the_movement_is_stored(
    api: TestClient, capture: Capture, store_path: Path
) -> None:
    notice = CARD_PURCHASE.replace(
        "SUPERMERCADO EJEMPLO ES", "TIENDA EJEMPLO 4000 1234 5678 9010 ES"
    )
    created = capture(notice)
    inbox = api.get("/api/inbox")
    answers = [
        created,
        inbox,
        api.post(f"/api/movements/{created.json()['movement_id']}/confirm"),
    ]

    assert inbox.json()["movements"][0]["merchant"] == "TIENDA EJEMPLO ES"
    # Fragments, so that a number cut only in part is caught too.
    for fragment in ("4000 1234", "5678 9010", "9010"):
        assert_nowhere(fragment, answers, store_path)


def test_a_long_number_in_a_contact_or_memo_is_cut_before_it_is_stored(
    api: TestClient, capture: Capture, store_path: Path
) -> None:
    created = capture(
        "Has recibido un Bizum de 25,00  EUR de Ana López G. 4000 1234 5678 9010 por "
        "Factura 4000 1234 5678 9011"
    )
    inbox = api.get("/api/inbox")

    movement = inbox.json()["movements"][0]
    assert (movement["contact"], movement["memo"]) == ("Ana López G.", "Factura")
    for fragment in ("4000 1234", "5678 9010", "9010", "9011"):
        assert_nowhere(fragment, [created, inbox], store_path)
