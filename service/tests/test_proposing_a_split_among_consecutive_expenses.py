from collections.abc import Callable

import httpx2
import pytest
from conftest import BIZUM_NO_MEMO, BIZUM_RECEIVED, CARD_REFUND, FakeAI
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]

# BIZUM_RECEIVED is 25,00 €, arriving on 05/11 at 13:00.


def expense(
    capture: Capture, ai: FakeAI, at: str, amount: str, merchant: str, category: str
) -> int:
    """A made-up card purchase at ('04/11 21:00') for amount ('41,37'), proposed in
    category; its id."""
    ai.answer = category
    notice = (
        f"Openbank info: pago con tu tarjeta **0000 el {at} por {amount} EUR "
        f"en {merchant}."
    )
    movement_id: int = capture(notice).json()["movement_id"]
    return movement_id


def refund(expense_id: int, cents: int) -> dict[str, object]:
    return {
        "amount_cents": cents,
        "kind": "refund",
        "category": None,
        "refund_of": expense_id,
    }


def test_a_payment_after_consecutive_expenses_is_split_in_proportion(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    dinner = expense(
        capture, ai, "04/11 21:00", "41,37", "RESTAURANTE EJEMPLO ES", "Ocio"
    )
    drinks = expense(capture, ai, "04/11 23:30", "19,83", "BAR EJEMPLO ES", "Ocio")

    payment = capture(BIZUM_RECEIVED).json()["movement_id"]

    movement = api.get(f"/api/movements/{payment}").json()
    assert movement["status"] == "pending"
    # 810,05 and 1689,95: the missing cent goes to the largest fraction.
    assert movement["splits"] == [refund(drinks, 810), refund(dinner, 1690)]
    assert movement["proposal"] == {
        "basis": "series",
        "reason": "Llegó tras varios gastos seguidos de la misma categoría y no cabe "
        "en el último: repartido entre ellos, primero lo que estuviera por cobrar y "
        "el resto en proporción a lo que le queda a cada uno.",
        "alternative": None,
    }


def test_what_an_expense_of_the_consecutive_ones_is_owed_is_settled_first(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    dinner = expense(
        capture, ai, "04/11 21:00", "41,37", "RESTAURANTE EJEMPLO ES", "Ocio"
    )
    drinks = expense(capture, ai, "04/11 23:30", "19,83", "BAR EJEMPLO ES", "Ocio")
    api.put(f"/api/movements/{dinner}/expected-refund", json={"amount_cents": 1000})

    payment = capture(BIZUM_RECEIVED).json()["movement_id"]

    movement = api.get(f"/api/movements/{payment}").json()
    assert movement["splits"] == [refund(drinks, 1500), refund(dinner, 1000)]


def test_another_category_in_between_cuts_the_consecutive_expenses(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    dinner = expense(
        capture, ai, "04/11 21:00", "41,37", "RESTAURANTE EJEMPLO ES", "Ocio"
    )
    expense(capture, ai, "04/11 22:00", "12,61", "TAXI EJEMPLO ES", "Transporte")
    expense(capture, ai, "04/11 23:30", "19,83", "BAR EJEMPLO ES", "Ocio")

    payment = capture(BIZUM_NO_MEMO).json()["movement_id"]

    movement = api.get(f"/api/movements/{payment}").json()
    assert movement["splits"] == [refund(dinner, 2500)]  # the latest it fits
    assert movement["proposal"]["basis"] == "search"


def test_an_expense_under_5_euros_neither_starts_nor_cuts_the_consecutive_expenses(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    dinner = expense(
        capture, ai, "04/11 21:00", "15,37", "RESTAURANTE EJEMPLO ES", "Ocio"
    )
    expense(capture, ai, "04/11 22:00", "4,99", "KIOSCO EJEMPLO ES", "Alimentación")
    drinks = expense(capture, ai, "04/11 23:30", "19,43", "BAR EJEMPLO ES", "Ocio")
    expense(capture, ai, "04/11 23:55", "2,13", "PARKING EJEMPLO ES", "Transporte")

    payment = capture(BIZUM_RECEIVED).json()["movement_id"]

    movement = api.get(f"/api/movements/{payment}").json()
    # 1395,83 and 1104,17.
    assert movement["splits"] == [refund(drinks, 1396), refund(dinner, 1104)]
    assert movement["proposal"]["basis"] == "series"


@pytest.mark.parametrize(
    ("drinks_at", "basis"), [("17:00", "series"), ("17:01", "fallback")]
)
def test_expenses_more_than_3_hours_apart_are_not_consecutive(
    api: TestClient, capture: Capture, ai: FakeAI, drinks_at: str, basis: str
) -> None:
    expense(capture, ai, "04/11 14:00", "15,37", "RESTAURANTE EJEMPLO ES", "Ocio")
    expense(capture, ai, f"04/11 {drinks_at}", "19,43", "BAR EJEMPLO ES", "Ocio")

    payment = capture(BIZUM_RECEIVED).json()["movement_id"]

    assert api.get(f"/api/movements/{payment}").json()["proposal"]["basis"] == basis


def test_an_expense_after_the_payment_is_not_one_of_the_consecutive_ones(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    expense(capture, ai, "04/11 09:00", "15,11", "CAFETERIA EJEMPLO ES", "Ocio")
    expense(capture, ai, "04/11 11:00", "15,19", "BAR EJEMPLO ES", "Ocio")

    # 25,00 € back on 04/11 at 10:15, between the two.
    payment = capture(CARD_REFUND.replace("59,90", "25,00")).json()["movement_id"]

    assert api.get(f"/api/movements/{payment}").json()["proposal"]["basis"] == (
        "fallback"
    )


def test_consecutive_expenses_count_across_midnight(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    expense(capture, ai, "04/11 23:00", "15,37", "RESTAURANTE EJEMPLO ES", "Ocio")
    expense(capture, ai, "05/11 01:30", "19,43", "BAR EJEMPLO ES", "Ocio")

    payment = capture(BIZUM_RECEIVED).json()["movement_id"]

    assert api.get(f"/api/movements/{payment}").json()["proposal"]["basis"] == "series"


def test_a_payment_that_fits_in_the_last_expense_goes_there(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    expense(capture, ai, "04/11 21:00", "41,37", "RESTAURANTE EJEMPLO ES", "Ocio")
    drinks = expense(capture, ai, "04/11 23:30", "30,77", "BAR EJEMPLO ES", "Ocio")

    payment = capture(BIZUM_NO_MEMO).json()["movement_id"]

    movement = api.get(f"/api/movements/{payment}").json()
    assert movement["splits"] == [refund(drinks, 2500)]
    assert movement["proposal"]["basis"] == "search"


def test_a_payment_that_fits_in_a_later_expense_under_5_euros_is_not_split(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    expense(capture, ai, "04/11 21:00", "10,37", "RESTAURANTE EJEMPLO ES", "Ocio")
    expense(capture, ai, "04/11 22:00", "10,61", "BAR EJEMPLO ES", "Ocio")
    api.post(  # pays back the bar but 1,01 €
        "/api/movements",
        json={"account": "Efectivo", "amount_cents": 960, "date": "2026-11-04"},
    )
    bus = expense(capture, ai, "04/11 23:00", "4,13", "BUS EJEMPLO ES", "Transporte")

    small = BIZUM_NO_MEMO.replace("25,00", "2,87")
    payment = capture(small).json()["movement_id"]

    movement = api.get(f"/api/movements/{payment}").json()
    assert movement["splits"] == [refund(bus, 287)]  # the latest it fits
    assert movement["proposal"]["basis"] == "search"


def test_a_payment_that_fits_in_none_is_proposed_as_before(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    expense(capture, ai, "04/11 21:00", "10,37", "RESTAURANTE EJEMPLO ES", "Ocio")
    expense(capture, ai, "04/11 23:30", "12,29", "BAR EJEMPLO ES", "Ocio")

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
    assert movement["proposal"]["basis"] == "fallback"
