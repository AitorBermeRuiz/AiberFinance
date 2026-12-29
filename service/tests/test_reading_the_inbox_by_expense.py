from collections.abc import Callable
from typing import Any

import httpx2
from conftest import BIZUM_NO_MEMO, BIZUM_RECEIVED, CARD_PURCHASE, TRANSFER_RECEIVED
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]


def ids(movements: list[dict[str, Any]]) -> list[int]:
    return [m["id"] for m in movements]


def test_a_payment_proposed_as_a_refund_waits_under_its_expense(
    api: TestClient, capture: Capture
) -> None:
    expense = capture(CARD_PURCHASE.replace("12,40", "40,10")).json()["movement_id"]
    payment = capture(BIZUM_NO_MEMO).json()["movement_id"]

    inbox = api.get("/api/inbox").json()

    [group] = inbox["by_expense"]
    assert group["expense"]["id"] == expense
    assert ids(group["payments"]) == [payment]
    assert group["expense"]["remaining_cents"] == 1510  # 40,10 - 25,00 proposed
    assert inbox["others"] == []
    assert inbox["count"] == 2


def test_an_expense_nobody_pays_back_is_a_group_without_payments(
    api: TestClient, capture: Capture
) -> None:
    expense = capture(CARD_PURCHASE).json()["movement_id"]

    [group] = api.get("/api/inbox").json()["by_expense"]

    assert group["expense"]["id"] == expense
    assert group["payments"] == []


def test_a_confirmed_expense_is_shown_while_a_payment_for_it_waits(
    api: TestClient, capture: Capture
) -> None:
    expense = capture(CARD_PURCHASE.replace("12,40", "40,10")).json()["movement_id"]
    payment = capture(BIZUM_NO_MEMO).json()["movement_id"]
    api.post(f"/api/movements/{expense}/confirm")

    inbox = api.get("/api/inbox").json()

    [group] = inbox["by_expense"]
    assert group["expense"]["id"] == expense
    assert group["expense"]["status"] == "confirmed"
    assert ids(group["payments"]) == [payment]
    assert inbox["count"] == 1  # only the payment is for the owner to tap


def test_money_that_pays_nothing_back_is_among_the_others(
    api: TestClient, capture: Capture
) -> None:
    income = capture(BIZUM_RECEIVED).json()["movement_id"]
    transfer = capture(TRANSFER_RECEIVED).json()["movement_id"]

    inbox = api.get("/api/inbox").json()

    assert inbox["by_expense"] == []
    assert ids(inbox["others"]) == [income, transfer]


def test_the_month_counts_what_is_pending_as_proposed(
    api: TestClient, capture: Capture
) -> None:
    capture(CARD_PURCHASE.replace("12,40", "40,10"))
    capture(CARD_PURCHASE.replace("03/11", "30/10").replace("12,40", "7,00"))
    capture(TRANSFER_RECEIVED)  # a transfer is neither expense nor income

    assert api.get("/api/inbox").json()["month"] == {
        "month": "2026-11",
        "expenses_cents": 4010,
        "income_cents": 0,
    }


def test_a_refund_lowers_the_month_expenses_and_is_no_income(
    api: TestClient, capture: Capture
) -> None:
    capture(CARD_PURCHASE.replace("12,40", "40,10"))
    capture(BIZUM_NO_MEMO)

    month = api.get("/api/inbox").json()["month"]

    assert month["expenses_cents"] == 1510
    assert month["income_cents"] == 0


def test_income_counts_in_the_month_it_is_dated_once_pending(
    api: TestClient, capture: Capture
) -> None:
    capture(BIZUM_RECEIVED)

    assert api.get("/api/inbox").json()["month"]["income_cents"] == 2500
