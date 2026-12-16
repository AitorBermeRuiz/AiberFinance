import sqlite3
from collections.abc import Callable
from pathlib import Path

import httpx2
import pytest
from conftest import (
    BIZUM_PURCHASE,
    BIZUM_RECEIVED,
    CAIXABANK_TRANSFER,
    CAPTURE_TOKEN,
    CARD_PURCHASE,
    DEMO_STARTUP_DATA,
    NOW,
    TRANSFER_MADE,
    TRANSFER_RECEIVED,
)
from fastapi.testclient import TestClient

from aiberfinance.api import create_app
from aiberfinance.store import Store

Capture = Callable[..., httpx2.Response]
PROPOSED_IN_OTROS = {
    "basis": "fallback",
    "reason": "No se parece a nada confirmado: va a Otros.",
    "alternative": None,
}
PROPOSED_IN_OTROS_INGRESOS = {
    "basis": "fallback",
    "reason": "Ningún gasto de los últimos 30 días tiene sitio para él: va a Otros "
    "ingresos.",
    "alternative": None,
}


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
                "contact": None,
                "memo": None,
                "status": "pending",
                "note": None,
                "transfer": None,
                "splits": [
                    {
                        "amount_cents": 1240,
                        "kind": "expense",
                        "category": "Otros",
                        "refund_of": None,
                    }
                ],
                "proposal": PROPOSED_IN_OTROS,
                "refunded_cents": 0,
                "remaining_cents": 1240,
                "expected_refund_cents": None,
                "owed_cents": None,
                "reconciled": False,
                "notice_amount_cents": None,
            }
        ],
        "same_as": [],
    }


def test_a_received_bizum_becomes_a_pending_income_in_otros_ingresos(
    api: TestClient, capture: Capture
) -> None:
    answer = capture(BIZUM_RECEIVED)

    assert answer.json()["status"] == "created"
    assert api.get("/api/inbox").json()["movements"] == [
        {
            "id": answer.json()["movement_id"],
            "account": "Openbank",
            "card": None,
            "date": "2026-11-05",  # no date in the text: the day it arrived
            "time": "13:00",
            "amount_cents": 2500,
            "merchant": None,
            "contact": "Ana López G.",
            "memo": "Cena",
            "status": "pending",
            "note": None,
            "transfer": None,
            "splits": [
                {
                    "amount_cents": 2500,
                    "kind": "income",
                    "category": "Otros ingresos",
                    "refund_of": None,
                }
            ],
            "proposal": PROPOSED_IN_OTROS_INGRESOS,
            "refunded_cents": None,
            "remaining_cents": None,
            "expected_refund_cents": None,
            "owed_cents": None,
            "reconciled": False,
            "notice_amount_cents": None,
        }
    ]


@pytest.mark.parametrize(
    ("raw_text", "movement"),
    [
        (
            BIZUM_PURCHASE,
            {
                "date": "2026-11-05",
                "time": "13:00",
                "amount_cents": -4735,
                "merchant": "TIENDA EJEMPLO S.L",
                "contact": None,
                "splits": [
                    {
                        "amount_cents": 4735,
                        "kind": "expense",
                        "category": "Otros",
                        "refund_of": None,
                    }
                ],
                "proposal": PROPOSED_IN_OTROS,
                "refunded_cents": 0,
                "remaining_cents": 4735,
                "expected_refund_cents": None,
                "owed_cents": None,
                "reconciled": False,
                "notice_amount_cents": None,
            },
        ),
        (
            TRANSFER_MADE,
            {
                "date": "2026-11-02",
                "time": "16:40",
                "amount_cents": -123456,
                "merchant": None,
                "contact": None,
                "splits": [
                    {
                        "amount_cents": 123456,
                        "kind": "expense",
                        "category": "Otros",
                        "refund_of": None,
                    }
                ],
                "proposal": PROPOSED_IN_OTROS,
                "refunded_cents": 0,
                "remaining_cents": 123456,
                "expected_refund_cents": None,
                "owed_cents": None,
                "reconciled": False,
                "notice_amount_cents": None,
            },
        ),
    ],
)
def test_every_other_openbank_movement_is_pending_in_the_openbank_account(
    api: TestClient, capture: Capture, raw_text: str, movement: dict[str, object]
) -> None:
    answer = capture(raw_text)

    assert answer.json()["status"] == "created"
    assert api.get("/api/inbox").json()["movements"] == [
        {
            "id": answer.json()["movement_id"],
            "account": "Openbank",
            "card": None,
            "memo": None,
            "status": "pending",
            "note": None,
            "transfer": None,
            **movement,
        }
    ]


def test_a_caixabank_transfer_alert_becomes_a_pending_expense_in_the_caixabank_account(
    api: TestClient, capture: Capture
) -> None:
    answer = capture(CAIXABANK_TRANSFER, "caixabank")

    assert answer.status_code == 200
    assert answer.json()["status"] == "created"
    [movement] = api.get("/api/inbox").json()["movements"]
    assert movement == {
        "id": answer.json()["movement_id"],
        "account": "CaixaBank",
        "card": None,
        "date": "2026-11-05",
        "time": "13:00",  # it writes no time: the one it arrived at
        "amount_cents": -26000,
        "merchant": None,
        # Who made it, as the email says: the owner.
        "contact": "ANA LOPEZ GARCIA",
        "memo": "ahorro casa",
        "status": "pending",
        "note": None,
        "transfer": None,
        "splits": [
            {
                "amount_cents": 26000,
                "kind": "expense",
                "category": "Otros",
                "refund_of": None,
            }
        ],
        "proposal": PROPOSED_IN_OTROS,
        "refunded_cents": 0,
        "remaining_cents": 26000,
        "expected_refund_cents": None,
        "owed_cents": None,
        "reconciled": False,
        "notice_amount_cents": None,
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
    assert api.get("/api/inbox").json() == {"count": 0, "movements": [], "same_as": []}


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


def test_a_bizum_when_the_bank_has_two_accounts_is_ignored(
    store_path: Path, tmp_path: Path
) -> None:
    startup = tmp_path / "startup.sql"
    startup.write_text(
        DEMO_STARTUP_DATA.read_text("utf-8")
        + "INSERT INTO account (name, kind, bank, start_date) VALUES "
        "('Otra cuenta Openbank', 'bank', 'openbank', '2026-11-01');",
        encoding="utf-8",
    )
    app = create_app(
        store_path, capture_token=CAPTURE_TOKEN, startup_data=startup, now=lambda: NOW
    )
    with TestClient(app) as api:
        answer = api.post(
            "/api/capture/notices",
            json={
                "source": "openbank",
                "raw_text": BIZUM_RECEIVED,
            },
            headers={"X-Api-Token": CAPTURE_TOKEN},
        )

        assert answer.json() == {"status": "ignored", "movement_id": None}
        assert api.get("/api/inbox").json() == {
            "count": 0,
            "movements": [],
            "same_as": [],
        }


def test_a_notice_for_a_card_whose_digits_two_cards_share_is_ignored(
    store_path: Path, tmp_path: Path
) -> None:
    startup = tmp_path / "startup.sql"
    startup.write_text(
        DEMO_STARTUP_DATA.read_text("utf-8")
        + "INSERT INTO card (account_id, kind, name, last4, start_date) VALUES "
        "((SELECT id FROM account WHERE name = 'Openbank'), 'credit', "
        "'Otra tarjeta', '0000', '2026-11-01');",
        encoding="utf-8",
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
        assert api.get("/api/inbox").json() == {
            "count": 0,
            "movements": [],
            "same_as": [],
        }


@pytest.mark.parametrize(
    ("amount_cents", "category"),
    [
        (-500, "No existe"),
        (500, "Otros"),  # an income in an expense category
        (-500, "Otros ingresos"),  # and the other way round
    ],
)
def test_a_movement_in_a_category_the_store_lacks_is_refused_and_stores_nothing(
    api: TestClient, store_path: Path, amount_cents: int, category: str
) -> None:
    with pytest.raises(LookupError):
        Store(store_path).add_movement(
            account_id=1,
            card_id=None,
            day=NOW.date(),
            time=None,
            amount_cents=amount_cents,
            source="manual",
            merchant="BAR EJEMPLO ES",
            category=category,
            basis="fallback",
            status="pending",
            created_at=NOW,
        )

    assert api.get("/api/inbox").json() == {"count": 0, "movements": [], "same_as": []}


def test_a_malformed_notice_is_refused_with_a_spanish_sentence(
    capture: Capture,
) -> None:
    answer = capture("")

    assert answer.status_code == 422
    assert answer.json() == {"detail": "Petición no válida en: body.raw_text."}


@pytest.mark.parametrize(
    ("raw_text", "source"),
    [
        # Notices that are not movements, in the shapes Openbank writes them.
        (
            "Aviso Openbank: no ha sido posible realizar la operación con tu tarjeta "
            "**0000 por 4,10 EUR por exceder el saldo disponible. +info: 91 0000000.",
            "openbank",
        ),
        (
            "Aviso Openbank: no se ha realizado la operación de 45,00 EUR con tu "
            "tarjeta **0000 por saldo insuficiente en tu cuenta asociada. .",
            "openbank",
        ),
        (
            "Aviso: Tienes un pago pendiente de tu tarjeta **0000.Haz un ingreso en la "
            "cuenta acabada en *0000 lo antes posible para evitar 33EUR en gastos. "
            "+info 900000000",
            "openbank",
        ),
        (
            "Has consultado el CVV de tu tarjeta acabada en **0000. Si no has sido tú, "
            "llámanos al 91 000 00 00",
            "openbank",
        ),
        (
            "Info: Accede a la app para confirmar el pago de tu compra con Bizum. "
            "+info: 900 000000",
            "openbank",
        ),
        # The advance notice of a card settlement counts in nothing.
        (
            "Info: Se cargarán 260,00EUR por liquidación tarjeta crédito. Ten el "
            "importe disponible en cuenta *0000 el ultimo día hábil de mes y evita "
            "impagos.",
            "openbank",
        ),
        ("Texto que no es ningún aviso", "openbank"),
        # Nothing received: no movement can be zero.
        ("Has recibido un Bizum de 0,00  EUR de Ana López G. por Cena", "openbank"),
        (CARD_PURCHASE.replace("03/11", "31/02"), "openbank"),  # no such day
        (CARD_PURCHASE.replace("13:45", "25:99"), "openbank"),  # no such time
        (CARD_PURCHASE.replace("12,40", "0,00"), "openbank"),  # nothing paid
        # An amount of thousands of digits: more than Python turns into a number.
        (CARD_PURCHASE.replace("12,40", "9" * 5000 + ",00"), "openbank"),
        # A card nobody has: the statement brings that purchase later.
        (CARD_PURCHASE.replace("**0000", "**9999"), "openbank"),
        # A CaixaBank card in an Openbank notice: never booked to another bank.
        (CARD_PURCHASE.replace("**0000", "**0003"), "openbank"),
        # CaixaBank sends emails: an Openbank notice under its name is none of them.
        (CARD_PURCHASE, "caixabank"),
        # Money in: no sample of a CaixaBank email of one has been seen yet.
        (CAIXABANK_TRANSFER.replace("CARGO", "ABONO"), "caixabank"),
        # An email under Openbank's name: no notice Openbank sends.
        (CAIXABANK_TRANSFER, "openbank"),
    ],
)
def test_any_other_notice_is_ignored_and_stores_nothing(
    api: TestClient, capture: Capture, raw_text: str, source: str
) -> None:
    answer = capture(raw_text, source)

    assert answer.status_code == 200
    assert answer.json() == {"status": "ignored", "movement_id": None}
    assert api.get("/api/inbox").json() == {"count": 0, "movements": [], "same_as": []}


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
        api.get("/api/accounts"),
        # Its summary and the change log's copy of the movement are scanned too.
        api.post(f"/api/movements/{created.json()['movement_id']}/confirm"),
    ]

    assert [a.status_code for a in answers] == [200, 200, 200, 422, 200, 200, 200]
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
