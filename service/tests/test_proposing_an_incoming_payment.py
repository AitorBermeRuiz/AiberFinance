from collections.abc import Callable
from pathlib import Path

import httpx2
from conftest import (
    BIZUM_RECEIVED,
    CAPTURE_TOKEN,
    CARD_REFUND,
    DEMO_STARTUP_DATA,
    NOW,
)
from fastapi.testclient import TestClient

from aiberfinance.api import create_app

Capture = Callable[..., httpx2.Response]


def purchase(capture: Capture, day: str, amount: str, merchant: str) -> int:
    """A made-up card purchase notice on day ('03/11') for amount ('12,40'); its id."""
    notice = (
        f"Openbank info: pago con tu tarjeta **0000 el {day} 13:45 por {amount} EUR "
        f"en {merchant}."
    )
    movement_id: int = capture(notice).json()["movement_id"]
    return movement_id


def expect_back(api: TestClient, expense: int, cents: int) -> None:
    """Mark an expense expected refund with that amount."""
    answer = api.put(
        f"/api/movements/{expense}/expected-refund", json={"amount_cents": cents}
    )
    assert answer.status_code == 200


def test_a_received_bizum_is_proposed_as_the_refund_of_the_latest_expense_it_fits(
    api: TestClient, capture: Capture
) -> None:
    purchase(capture, "31/10", "70,00", "CINES EJEMPLO ES")  # fits, but older
    dinner = purchase(capture, "01/11", "40,10", "RESTAURANTE EJEMPLO ES")
    purchase(capture, "04/11", "10,00", "BAR EJEMPLO ES")  # the latest: 25 € do not fit

    payment = capture(BIZUM_RECEIVED).json()["movement_id"]

    movement = api.get(f"/api/movements/{payment}").json()
    assert movement["status"] == "pending"
    assert movement["splits"] == [
        {"amount_cents": 2500, "kind": "refund", "category": None, "refund_of": dinner}
    ]
    assert movement["proposal"] == {
        "basis": "search",
        "reason": "Reembolso de RESTAURANTE EJEMPLO ES del 01/11: el gasto más "
        "reciente de los últimos 30 días donde cabe.",
        "alternative": None,
    }


INCOME_IN_OTROS_INGRESOS = {
    "basis": "fallback",
    "reason": "Ningún gasto de los últimos 30 días tiene sitio para él: va a Otros "
    "ingresos.",
    "alternative": None,
}


def test_with_no_expense_where_it_fits_it_is_proposed_as_income_saying_why(
    api: TestClient, capture: Capture
) -> None:
    purchase(capture, "05/10", "90,00", "MUEBLES EJEMPLO ES")  # 31 days before
    purchase(capture, "04/11", "24,99", "BAR EJEMPLO ES")  # one cent short
    purchase(capture, "06/11", "35,00", "CINES EJEMPLO ES")  # after the payment

    payment = capture(BIZUM_RECEIVED).json()["movement_id"]

    movement = api.get(f"/api/movements/{payment}").json()
    assert movement["splits"] == [
        {
            "amount_cents": 2500,
            "kind": "income",
            "category": "Otros ingresos",
            "refund_of": None,
        }
    ]
    assert movement["proposal"] == INCOME_IN_OTROS_INGRESOS


def test_an_expense_30_days_before_and_one_of_exactly_the_amount_are_candidates(
    api: TestClient, capture: Capture
) -> None:
    oldest = purchase(capture, "06/10", "90,00", "MUEBLES EJEMPLO ES")
    exact = purchase(capture, "04/11", "25,00", "BAR EJEMPLO ES")

    first = capture(BIZUM_RECEIVED).json()["movement_id"]
    second = capture(BIZUM_RECEIVED).json()["movement_id"]

    refunds = [
        api.get(f"/api/movements/{payment}").json()["splits"][0]["refund_of"]
        for payment in (first, second)
    ]
    assert refunds == [exact, oldest]


def test_a_pending_refund_already_counts_against_what_its_expense_has_left(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "01/11", "40,10", "RESTAURANTE EJEMPLO ES")

    first = capture(BIZUM_RECEIVED).json()["movement_id"]
    second = capture(BIZUM_RECEIVED).json()["movement_id"]

    assert api.get(f"/api/movements/{first}").json()["splits"][0]["refund_of"] == dinner
    assert api.get(f"/api/movements/{second}").json()["proposal"] == (
        INCOME_IN_OTROS_INGRESOS
    )
    expense = api.get(f"/api/movements/{dinner}").json()
    assert (expense["refunded_cents"], expense["remaining_cents"]) == (2500, 1510)


def test_cash_received_with_plus_goes_through_the_same_search(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "01/11", "40,10", "RESTAURANTE EJEMPLO ES")

    movement = api.post(
        "/api/movements",
        json={
            "account": "Efectivo",
            "amount_cents": 2000,
            "date": "2026-11-04",
            "memo": "Me devuelve Ana",
        },
    ).json()

    assert movement["status"] == "pending"
    assert movement["splits"] == [
        {"amount_cents": 2000, "kind": "refund", "category": None, "refund_of": dinner}
    ]
    assert movement["proposal"]["basis"] == "search"


def test_a_refund_from_a_merchant_is_proposed_like_one_from_a_contact(
    api: TestClient, capture: Capture
) -> None:
    shoes = purchase(capture, "02/11", "59,90", "ZAPATERIA EJEMPLO ES")

    answer = capture(CARD_REFUND)

    movement = api.get(f"/api/movements/{answer.json()['movement_id']}").json()
    assert (movement["card"], movement["merchant"], movement["amount_cents"]) == (
        "Tarjeta de débito",
        "ZAPATERIA EJEMPLO ES",
        5990,
    )
    assert movement["splits"] == [
        {"amount_cents": 5990, "kind": "refund", "category": None, "refund_of": shoes}
    ]


def test_a_payment_equal_to_what_an_expected_refund_is_owed_goes_there_first(
    api: TestClient, capture: Capture
) -> None:
    cinema = purchase(capture, "31/10", "70,00", "CINES EJEMPLO ES")
    dinner = purchase(capture, "01/11", "40,10", "RESTAURANTE EJEMPLO ES")
    expect_back(api, cinema, 2500)
    expect_back(api, dinner, 3000)  # later, and 25 € fit in what it is owed

    payment = capture(BIZUM_RECEIVED).json()["movement_id"]

    movement = api.get(f"/api/movements/{payment}").json()
    assert movement["status"] == "pending"
    assert movement["splits"] == [
        {"amount_cents": 2500, "kind": "refund", "category": None, "refund_of": cinema}
    ]
    assert movement["proposal"] == {
        "basis": "expected_exact",
        "reason": "Reembolso de CINES EJEMPLO ES del 31/10: estaba por cobrar y le "
        "faltaba justo este importe.",
        "alternative": None,
    }


def test_what_an_expected_refund_is_owed_counts_the_refunds_it_already_has(
    api: TestClient, capture: Capture
) -> None:
    cinema = purchase(capture, "31/10", "70,00", "CINES EJEMPLO ES")
    purchase(capture, "01/11", "40,10", "RESTAURANTE EJEMPLO ES")
    expect_back(api, cinema, 3300)
    api.post(
        "/api/movements",
        json={"account": "Efectivo", "amount_cents": 800, "date": "2026-11-04"},
    )  # leaves 25 € owed

    payment = capture(BIZUM_RECEIVED).json()["movement_id"]

    movement = api.get(f"/api/movements/{payment}").json()
    assert movement["splits"][0]["refund_of"] == cinema
    assert movement["proposal"]["basis"] == "expected_exact"


def test_a_payment_that_fits_in_what_an_expected_refund_is_owed_goes_there_next(
    api: TestClient, capture: Capture
) -> None:
    cinema = purchase(capture, "31/10", "70,00", "CINES EJEMPLO ES")
    purchase(capture, "01/11", "40,10", "RESTAURANTE EJEMPLO ES")  # the latest it fits
    expect_back(api, cinema, 3000)

    payment = capture(BIZUM_RECEIVED).json()["movement_id"]

    movement = api.get(f"/api/movements/{payment}").json()
    assert movement["status"] == "pending"
    assert movement["splits"][0]["refund_of"] == cinema
    assert movement["proposal"] == {
        "basis": "expected",
        "reason": "Reembolso de CINES EJEMPLO ES del 31/10: estaba por cobrar y "
        "este pago cabía en lo que le faltaba.",
        "alternative": None,
    }


def test_a_payment_bigger_than_what_is_owed_goes_to_the_latest_expense_it_fits(
    api: TestClient, capture: Capture
) -> None:
    cinema = purchase(capture, "31/10", "70,00", "CINES EJEMPLO ES")
    dinner = purchase(capture, "01/11", "40,10", "RESTAURANTE EJEMPLO ES")
    expect_back(api, cinema, 2499)

    payment = capture(BIZUM_RECEIVED).json()["movement_id"]

    movement = api.get(f"/api/movements/{payment}").json()
    assert movement["splits"][0]["refund_of"] == dinner
    assert movement["proposal"]["basis"] == "search"


def test_an_expected_refund_already_collected_is_no_longer_preferred(
    api: TestClient, capture: Capture
) -> None:
    cinema = purchase(capture, "31/10", "70,00", "CINES EJEMPLO ES")
    dinner = purchase(capture, "01/11", "40,10", "RESTAURANTE EJEMPLO ES")
    expect_back(api, cinema, 2500)

    first = capture(BIZUM_RECEIVED).json()["movement_id"]
    second = capture(BIZUM_RECEIVED).json()["movement_id"]

    refunds = [
        api.get(f"/api/movements/{payment}").json()["splits"][0]["refund_of"]
        for payment in (first, second)
    ]
    assert refunds == [cinema, dinner]
    marked = api.get(f"/api/movements/{cinema}").json()
    assert (marked["expected_refund_cents"], marked["owed_cents"]) == (2500, 0)


def test_a_payment_that_fits_never_goes_to_the_expected_refund_of_an_asset(
    store_path: Path, tmp_path: Path
) -> None:
    startup = tmp_path / "startup.sql"
    startup.write_text(
        DEMO_STARTUP_DATA.read_text("utf-8")
        + "INSERT INTO asset (name) VALUES ('Piso');"
        "INSERT INTO category (name, kind, description, asset_id) VALUES "
        "('Piso', 'expense', 'Lo que paga el piso alquilado.', "
        "(SELECT id FROM asset WHERE name = 'Piso'));",
        encoding="utf-8",
    )
    app = create_app(
        store_path, capture_token=CAPTURE_TOKEN, startup_data=startup, now=lambda: NOW
    )
    with TestClient(app) as api:

        def capture(raw_text: str) -> httpx2.Response:
            return api.post(
                "/api/capture/notices",
                json={"source": "openbank", "raw_text": raw_text},
                headers={"X-Api-Token": CAPTURE_TOKEN},
            )

        power = purchase(capture, "02/11", "62,00", "LUZ EJEMPLO ES")  # the latest
        dinner = purchase(capture, "01/11", "40,10", "RESTAURANTE EJEMPLO ES")
        api.put(f"/api/movements/{power}/splits", json={"category": "Piso"})
        expect_back(api, power, 6200)
        expect_back(api, dinner, 3000)

        fits = capture(BIZUM_RECEIVED).json()["movement_id"]
        exact = capture(
            "Has recibido un Bizum de 62,00  EUR de Luis Pérez M. por Luz"
        ).json()["movement_id"]

        # Only its tenant's rule settles it in part; the exact amount still finds it.
        refunds = [
            api.get(f"/api/movements/{payment}").json()["splits"][0]["refund_of"]
            for payment in (fits, exact)
        ]
        assert refunds == [dinner, power]
