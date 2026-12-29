from collections.abc import Callable

import httpx2
from conftest import BIZUM_NO_MEMO, BIZUM_RECEIVED, CARD_PURCHASE
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]


def spent(api: TestClient, month: str) -> dict[str, int]:
    budget = api.get("/api/budget", params={"month": month}).json()
    assert budget["month"] == month
    return {row["category"]: row["spent_cents"] for row in budget["categories"]}


# The spec's example: notice in, pending in the inbox, confirmed, counted by the budget.
def test_a_card_purchase_counts_as_spent_while_pending_and_once_confirmed(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    assert api.get("/api/inbox").json()["count"] == 1
    assert spent(api, "2026-11")["Otros"] == 1240

    api.post(f"/api/movements/{movement_id}/confirm")

    assert api.get("/api/inbox").json()["count"] == 0
    assert spent(api, "2026-11")["Otros"] == 1240


def test_an_expense_counts_only_in_the_month_it_is_dated(
    api: TestClient, capture: Capture
) -> None:
    capture(CARD_PURCHASE)
    capture(CARD_PURCHASE.replace("03/11", "30/10").replace("12,40", "7,00"))

    assert spent(api, "2026-11")["Otros"] == 1240
    assert spent(api, "2026-10")["Otros"] == 700
    assert spent(api, "2026-12")["Otros"] == 0


def test_every_expense_category_is_listed_and_no_income_one(api: TestClient) -> None:
    assert spent(api, "2026-11") == {
        "Alimentación": 0,
        "Cuidado personal": 0,
        "Formación": 0,
        "Hogar": 0,
        "Ocio": 0,
        "Ropa": 0,
        "Suscripciones": 0,
        "Transporte": 0,
        "Otros": 0,
    }


def test_the_budget_is_of_this_month_when_no_month_is_asked(api: TestClient) -> None:
    assert api.get("/api/budget").json()["month"] == "2026-11"


def test_a_month_written_wrong_is_refused_with_a_spanish_sentence(
    api: TestClient,
) -> None:
    answer = api.get("/api/budget", params={"month": "2026-13"})

    assert answer.status_code == 422
    assert answer.json() == {"detail": "Petición no válida en: query.month."}


def test_a_refund_lowers_its_expense_in_that_expense_category_and_month(
    api: TestClient, capture: Capture
) -> None:
    capture(CARD_PURCHASE.replace("12,40", "40,10"))
    payment = capture(BIZUM_NO_MEMO).json()["movement_id"]
    assert spent(api, "2026-11")["Otros"] == 1510  # pending, it counts as proposed

    api.post(f"/api/movements/{payment}/confirm")

    assert spent(api, "2026-11")["Otros"] == 1510


def test_a_refund_arriving_the_next_month_lowers_the_month_of_its_expense(
    api: TestClient, capture: Capture
) -> None:
    capture(CARD_PURCHASE.replace("03/11", "25/10").replace("12,40", "40,10"))
    capture(BIZUM_RECEIVED.replace("Cena", "Supermercado"))  # 5 November

    assert spent(api, "2026-10")["Otros"] == 1510
    assert spent(api, "2026-11")["Otros"] == 0
