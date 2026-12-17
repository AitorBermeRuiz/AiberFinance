from collections.abc import Callable
from pathlib import Path

import httpx2
import pytest
from conftest import (
    BIZUM_RECEIVED,
    CAIXABANK_TRANSFER,
    CAPTURE_TOKEN,
    CARD_PURCHASE,
    DEMO_STARTUP_DATA,
    NOW,
)
from fastapi.testclient import TestClient

from aiberfinance.api import create_app

Capture = Callable[..., httpx2.Response]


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
        assert api.get("/api/inbox").json()["count"] == 0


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
        assert api.get("/api/inbox").json()["count"] == 0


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
    assert api.get("/api/inbox").json()["count"] == 0
