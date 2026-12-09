import sqlite3
from collections.abc import Callable
from pathlib import Path

import httpx2
import pytest
from conftest import CAPTURE_TOKEN, CARD_PURCHASE, DEMO_STARTUP_DATA, NOW
from fastapi.testclient import TestClient

from aiberfinance.api import create_app
from aiberfinance.store import Store

Capture = Callable[..., httpx2.Response]


def test_a_card_purchase_notice_becomes_a_pending_expense_in_otros(
    api: TestClient, capture: Capture
) -> None:
    answer = capture(CARD_PURCHASE)

    assert answer.status_code == 200
    assert answer.json()["status"] == "created"
    assert api.get("/api/inbox").json() == {
        "count": 1,
        "movements": [
            {
                "id": answer.json()["movement_id"],
                "account": "Openbank",
                "card": "Tarjeta de débito",
                "date": "2026-11-03",
                "time": "13:45",
                "amount_cents": -1240,
                "merchant": "SUPERMERCADO EJEMPLO ES",
                "splits": [
                    {"amount_cents": 1240, "kind": "expense", "category": "Otros"}
                ],
            }
        ],
    }


@pytest.mark.parametrize("headers", [{}, {"X-Api-Token": "wrong-token"}])
def test_a_notice_without_the_right_token_is_refused_and_stores_nothing(
    api: TestClient, headers: dict[str, str]
) -> None:
    answer = api.post(
        "/api/capture/notices",
        json={"source": "openbank", "raw_text": CARD_PURCHASE},
        headers=headers,
    )

    assert answer.status_code == 401
    assert api.get("/api/inbox").json() == {"count": 0, "movements": []}


def test_a_caller_without_the_token_learns_nothing_about_the_body(
    api: TestClient,
) -> None:
    answer = api.post("/api/capture/notices", json={"text": "not a notice"})

    assert answer.status_code == 401
    assert answer.json() == {"detail": "Falta el token de captura o no es el correcto."}


def test_a_caller_without_the_token_learns_nothing_from_a_body_that_is_not_json(
    api: TestClient,
) -> None:
    answer = api.post(
        "/api/capture/notices",
        content="{not json",
        headers={"Content-Type": "application/json"},
    )

    assert answer.status_code == 401


def test_a_notice_for_a_card_whose_digits_two_cards_share_is_ignored(
    store_path: Path, tmp_path: Path
) -> None:
    startup = tmp_path / "startup.sql"
    startup.write_text(
        DEMO_STARTUP_DATA.read_text()
        + "INSERT INTO card (account_id, kind, name, last4, start_date) VALUES "
        "((SELECT id FROM account WHERE name = 'Openbank'), 'credit', "
        "'Otra tarjeta', '0000', '2026-11-01');"
    )
    app = create_app(
        store_path, capture_token=CAPTURE_TOKEN, startup_data=startup, now=lambda: NOW
    )
    with TestClient(app) as api:
        answer = api.post(
            "/api/capture/notices",
            json={"source": "openbank", "raw_text": CARD_PURCHASE},
            headers={"X-Api-Token": CAPTURE_TOKEN},
        )

        assert answer.json() == {"status": "ignored", "movement_id": None}
        assert api.get("/api/inbox").json() == {"count": 0, "movements": []}


def test_an_expense_in_a_category_the_store_lacks_is_refused_and_stores_nothing(
    api: TestClient, store_path: Path
) -> None:
    with pytest.raises(LookupError):
        Store(store_path).add_expense(
            account_id=1,
            card_id=None,
            day=NOW.date(),
            time=None,
            amount_cents=500,
            source="manual",
            merchant="BAR EJEMPLO ES",
            category="No existe",
            status="pending",
            created_at=NOW,
        )

    assert api.get("/api/inbox").json() == {"count": 0, "movements": []}


def test_a_malformed_notice_is_refused_with_a_spanish_sentence(
    capture: Capture,
) -> None:
    answer = capture("")

    assert answer.status_code == 422
    assert answer.json() == {"detail": "Petición no válida en: body.raw_text."}


@pytest.mark.parametrize(
    ("raw_text", "source"),
    [
        # Readable, but a received Bizum becomes a movement only in milestone 2.
        ("Has recibido un Bizum de 25,00  EUR de Ana López G. por Cena", "openbank"),
        ("Has consultado el CVV de tu tarjeta acabada en 0000", "openbank"),
        ("Texto que no es ningún aviso", "openbank"),
        (CARD_PURCHASE.replace("03/11", "31/02"), "openbank"),  # no such day
        (CARD_PURCHASE.replace("13:45", "25:99"), "openbank"),  # no such time
        (CARD_PURCHASE.replace("12,40", "0,00"), "openbank"),  # nothing paid
        # A card nobody has: the statement brings that purchase later.
        (CARD_PURCHASE.replace("**0000", "**9999"), "openbank"),
        # A CaixaBank card in an Openbank notice: never booked to another bank.
        (CARD_PURCHASE.replace("**0000", "**0003"), "openbank"),
        # CaixaBank emails are read in a later milestone.
        (CARD_PURCHASE, "caixabank"),
    ],
)
def test_any_other_notice_is_ignored_and_stores_nothing(
    api: TestClient, capture: Capture, raw_text: str, source: str
) -> None:
    answer = capture(raw_text, source)

    assert answer.status_code == 200
    assert answer.json() == {"status": "ignored", "movement_id": None}
    assert api.get("/api/inbox").json() == {"count": 0, "movements": []}


def test_no_response_and_no_stored_text_holds_the_last_four_digits(
    api: TestClient, capture: Capture, store_path: Path
) -> None:
    created = capture(CARD_PURCHASE)
    answers = [
        created,
        capture(CARD_PURCHASE + " " + "x" * 2000),  # too long: refused with a 422
        api.get("/api/inbox"),
        # Its summary and the change log's copy of the movement are scanned too.
        api.post(f"/api/movements/{created.json()['movement_id']}/confirm"),
    ]

    assert [a.status_code for a in answers] == [200, 422, 200, 200]
    assert_nowhere("0000", answers, store_path)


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


def assert_nowhere(text: str, answers: list[httpx2.Response], store_path: Path) -> None:
    """No answer and no stored text holds text; only card.last4 may (ADR 0009)."""
    for answer in answers:
        assert text not in answer.text
    with sqlite3.connect(store_path) as connection:
        tables = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
        for (table,) in tables:
            cursor = connection.execute(f"SELECT * FROM {table}")
            columns = [d[0] for d in cursor.description]
            for row in cursor:
                for column, value in zip(columns, row, strict=True):
                    if (table, column) != ("card", "last4") and isinstance(value, str):
                        assert text not in value, f"{table}.{column}"
