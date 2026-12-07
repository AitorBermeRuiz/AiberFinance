import sqlite3
from collections.abc import Callable
from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]

# Made-up notice in the exact shape Openbank sends; card **0000 is the demo debit card.
CARD_PURCHASE = (
    "Openbank info: pago con tu tarjeta **0000 el 03/11 13:45 por 12,40 EUR en "
    "SUPERMERCADO EJEMPLO ES."
)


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
        # A card nobody has: the statement brings that purchase later.
        (CARD_PURCHASE.replace("**0000", "**9999"), "openbank"),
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
    answers = [
        capture(CARD_PURCHASE),
        capture(CARD_PURCHASE + " " + "x" * 2000),  # too long: refused with a 422
        api.get("/api/inbox"),
    ]

    assert [a.status_code for a in answers] == [200, 422, 200]
    for answer in answers:
        assert "0000" not in answer.text
    # Every text in every table; only card.last4 may hold them (ADR 0009).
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
                        assert "0000" not in value, f"{table}.{column}"
