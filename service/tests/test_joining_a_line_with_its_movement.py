"""Joining: a line of the statement joins by itself the recorded movement of its account
and card, same direction and exact amount, dated within three days of the line's day."""

from collections.abc import Callable
from datetime import timedelta

import httpx2
from conftest import (
    CARD_PURCHASE,
    Clock,
    card_purchase_line,
    openbank_account_file,
    upload,
)
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]
# A purchase of 03/11, booked and valued on 05/11, as the bank writes a card purchase.
LINE = card_purchase_line("03/11/2026", "SUPERMERCADO EJEMPLO", "-12,40", "987,60")


def joined(api: TestClient, *lines: tuple[str, ...]) -> int:
    (imported,) = upload(api, ("extracto.xls", openbank_account_file(*lines))).json()[
        "files"
    ]
    assert imported["outcome"] == "imported"
    return int(imported["lines_joined"])


def test_a_captured_expense_joins_its_line_valued_two_days_later(
    api: TestClient, capture: Capture
) -> None:
    capture(CARD_PURCHASE)  # 12,40 € at SUPERMERCADO EJEMPLO ES on 03/11

    assert joined(api, LINE) == 1


def test_an_expense_four_days_from_the_lines_day_does_not_join(
    api: TestClient, capture: Capture, clock: Clock
) -> None:
    clock.now += timedelta(days=3)  # so a notice of 07/11 is no future one
    capture(CARD_PURCHASE.replace("03/11", "07/11"))

    assert joined(api, LINE) == 0


def test_an_expense_entered_by_hand_joins_its_line(api: TestClient) -> None:
    entered = api.post(
        "/api/movements",
        json={"account": "Openbank", "amount_cents": -1240, "date": "2026-11-06"},
    )
    assert entered.status_code == 200

    assert joined(api, LINE) == 1


def test_another_amount_or_direction_does_not_join(
    api: TestClient, capture: Capture
) -> None:
    capture(CARD_PURCHASE)
    refund = ("05/11/2026", "05/11/2026", LINE[2], "12,40", "1.012,40")
    # Another amount joins only on the purchase's own day (the line's is 04/11).
    other = card_purchase_line("04/11/2026", "SUPERMERCADO EJEMPLO", "-12,41", "987,60")

    assert joined(api, refund, other) == 0


def test_a_credit_card_purchase_does_not_join_a_line_of_the_account(
    api: TestClient, capture: Capture
) -> None:
    capture(CARD_PURCHASE.replace("**0000", "**0001"))  # the demo's credit card

    assert joined(api, LINE) == 0


def test_a_movement_joins_one_line_only(api: TestClient, capture: Capture) -> None:
    capture(CARD_PURCHASE)
    again = (*LINE[:4], "975,20")

    assert joined(api, again, LINE) == 1


def test_a_line_already_uploaded_joins_nothing_new(
    api: TestClient, capture: Capture
) -> None:
    capture(CARD_PURCHASE)
    joined(api, LINE)
    capture(CARD_PURCHASE)  # the same purchase captured again: a second movement

    assert joined(api, LINE) == 0


def reconciled(api: TestClient, *movement_ids: int) -> list[bool]:
    return [api.get(f"/api/movements/{m}").json()["reconciled"] for m in movement_ids]


def bought(capture: Capture, day: str, merchant: str) -> int:
    """A made-up card purchase of 20,13 € at merchant on day ('03/11'); its id."""
    notice = (
        f"Openbank info: pago con tu tarjeta **0000 el {day} 10:00 por 20,13 EUR en "
        f"{merchant}."
    )
    movement_id: int = capture(notice).json()["movement_id"]
    return movement_id


def test_of_several_movements_the_line_joins_the_one_of_the_nearest_date(
    api: TestClient, capture: Capture
) -> None:
    farther = bought(capture, "02/11", "LIBRERIA EJEMPLO ES")
    nearer = bought(capture, "04/11", "LIBRERIA EJEMPLO ES")

    joined(api, card_purchase_line("04/11/2026", "LIBRERIA EJEMPLO", "-20,13", "9,00"))

    assert reconciled(api, farther, nearer) == [False, True]


def test_at_the_same_distance_the_line_joins_the_merchant_its_text_starts_with(
    api: TestClient, capture: Capture
) -> None:
    other = bought(capture, "03/11", "PANADERIA EJEMPLO ES")
    named = bought(capture, "05/11", "LIBRERIA EJEMPLO ES")

    joined(api, card_purchase_line("04/11/2026", "LIBRERIA EJEMPLO", "-20,13", "9,00"))

    assert reconciled(api, other, named) == [False, True]


def test_a_bizum_joins_the_contact_the_line_names_in_its_statement_form(
    api: TestClient, capture: Capture
) -> None:
    other = capture(
        "Has recibido un Bizum de 25,00  EUR de Luis Pérez Martín por Cena"
    ).json()["movement_id"]
    named = capture(
        "Has recibido un Bizum de 25,00  EUR de Ana López García por Cena"
    ).json()["movement_id"]
    line = (
        "05/11/2026",
        "05/11/2026",
        "BIZUM DE ANA L G CONCEPTO Cena",
        "25,00",
        "9,00",
    )

    joined(api, line)

    assert reconciled(api, other, named) == [False, True]


def test_a_movement_is_not_reconciled_until_a_line_joins_it(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    assert reconciled(api, movement_id) == [False]

    joined(api, LINE)

    assert reconciled(api, movement_id) == [True]
