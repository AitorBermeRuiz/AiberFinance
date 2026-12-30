"""A payment, or a part of it, that pays back an expense category and no one expense: it
lowers what the category spent in the month of the payment and is never income."""

from typing import Any

import httpx2
from conftest import Capture
from fastapi.testclient import TestClient

FOOD = "Alimentación"


def expense(
    api: TestClient, euros_cents: int, category: str = FOOD, day: str = "2026-11-02"
) -> int:
    """A confirmed expense entered by hand; its id."""
    answer = api.post(
        "/api/movements",
        json={
            "account": "Efectivo",
            "amount_cents": -euros_cents,
            "date": day,
            "memo": "Compra",
            "category": category,
        },
    )
    assert answer.status_code == 200, answer.text
    return int(answer.json()["id"])


def payment(api: TestClient, cents: int, day: str = "2026-11-04") -> int:
    """Cash received, confirmed as income until the owner says what it is; its id."""
    answer = api.post(
        "/api/movements",
        json={
            "account": "Efectivo",
            "amount_cents": cents,
            "date": day,
            "memo": "Recibido",
            "category": "Otros ingresos",
        },
    )
    assert answer.status_code == 200, answer.text
    return int(answer.json()["id"])


def bizum(capture: Capture, amount: str) -> int:
    notice = f"Has recibido un Bizum de {amount}  EUR de Ana López G. por Gracias"
    return int(capture(notice).json()["movement_id"])


def choose(api: TestClient, movement: int, **choice: Any) -> httpx2.Response:
    return api.put(f"/api/movements/{movement}/splits", json=choice)


def refund_food(api: TestClient, cents: int, day: str = "2026-11-04") -> int:
    """A payment saved as the refund of the food category; its id."""
    paid = payment(api, cents, day)
    answer = choose(api, paid, refund_category=FOOD)
    assert answer.status_code == 200, answer.text
    return paid


def movement(api: TestClient, movement_id: int) -> dict[str, Any]:
    body: dict[str, Any] = api.get(f"/api/movements/{movement_id}").json()
    return body


def spent(api: TestClient, month: str = "2026-11", category: str = FOOD) -> int:
    budget = api.get("/api/budget", params={"month": month}).json()
    return next(
        int(c["spent_cents"]) for c in budget["categories"] if c["category"] == category
    )


def test_it_lowers_the_category_in_the_month_of_the_payment_and_is_not_income(
    api: TestClient, capture: Capture
) -> None:
    expense(api, 5000)
    paid = bizum(capture, "20,00")

    answer = choose(api, paid, refund_category=FOOD)

    assert answer.status_code == 200, answer.text
    assert answer.json()["summary"] == (
        "Confirmado Ana López G. 20,00 € del 05/11 en Reembolso de Alimentación."
    )
    saved = movement(api, paid)
    assert saved["status"] == "confirmed"
    assert saved["splits"] == [
        {"amount_cents": 2000, "kind": "refund", "category": FOOD, "refund_of": None}
    ]
    assert spent(api) == 3000
    summary = api.get("/api/summary", params={"month": "2026-11"}).json()
    this_month = next(m for m in summary["year"] if m["month"] == "2026-11")
    assert (this_month["expenses_cents"], this_month["income_cents"]) == (3000, 0)
    assert summary["income_by_category"] == []
    assert {c["category"]: c["spent_cents"] for c in summary["categories"]}[
        FOOD
    ] == 3000
    assert summary["days"][-1]["spent_cents"] == 3000
    year = api.get("/api/budget/year", params={"year": 2026}).json()
    assert str(3000) in str(year)
    inbox = api.get("/api/inbox").json()["month"]
    assert (inbox["expenses_cents"], inbox["income_cents"]) == (3000, 0)


def test_a_payment_of_another_month_lowers_that_month(api: TestClient) -> None:
    expense(api, 5000, day="2026-10-30")
    expense(api, 1000, day="2026-11-02")

    refund_food(api, 700, day="2026-11-04")

    assert (spent(api, "2026-10"), spent(api, "2026-11")) == (5000, 300)


def test_the_days_of_the_summary_never_go_below_zero(api: TestClient) -> None:
    refund_day = "2026-11-02"
    expense(api, 5000, day="2026-11-04")
    refund_food(api, 2000, day=refund_day)

    days = api.get("/api/summary", params={"month": "2026-11"}).json()["days"]

    assert [d["spent_cents"] for d in days] == [0, 0, 0, 3000, 3000]


def test_more_than_the_category_has_left_is_refused_and_exactly_that_is_accepted(
    api: TestClient,
) -> None:
    expense(api, 5000)
    refund_food(api, 1000)
    paid = payment(api, 4001)
    before = movement(api, paid)
    changes = api.get("/api/changes").json()

    refused = choose(api, paid, refund_category=FOOD)

    assert refused.status_code == 409
    assert refused.json() == {
        "detail": "En Alimentación quedan 40,00 € gastados en noviembre de 2026: no "
        "cabe un reembolso de 40,01 €."
    }
    assert movement(api, paid) == before
    assert api.get("/api/changes").json() == changes
    assert spent(api) == 4000
    exact = payment(api, 4000)
    assert choose(api, exact, refund_category=FOOD).status_code == 200
    assert spent(api) == 0


def test_it_can_be_one_part_of_several(api: TestClient) -> None:
    dinner = expense(api, 3000, "Ocio")
    expense(api, 5000)
    paid = payment(api, 6000)

    answer = choose(
        api,
        paid,
        parts=[
            {"amount_cents": 2500, "refund_of": dinner},
            {"amount_cents": 3000, "refund_category": FOOD},
            {"amount_cents": 500, "category": "Otros ingresos"},
        ],
    )

    assert answer.status_code == 200, answer.text
    assert [
        (s["kind"], s["category"], s["amount_cents"])
        for s in movement(api, paid)["splits"]
    ] == [
        ("refund", None, 2500),
        ("refund", FOOD, 3000),
        ("income", "Otros ingresos", 500),
    ]
    assert (spent(api, category="Ocio"), spent(api)) == (500, 2000)


def test_the_parts_that_reach_one_category_are_held_to_it_together(
    api: TestClient,
) -> None:
    groceries = expense(api, 5000)
    paid = payment(api, 6000)

    answer = choose(
        api,
        paid,
        parts=[
            {"amount_cents": 3000, "refund_of": groceries},
            {"amount_cents": 3000, "refund_category": FOOD},
        ],
    )

    assert answer.status_code == 409
    assert answer.json()["detail"] == (
        "En Alimentación quedan 20,00 € gastados en noviembre de 2026: no cabe un "
        "reembolso de 30,00 €."
    )


def test_the_refund_of_an_expense_is_held_to_what_its_category_has_left(
    api: TestClient,
) -> None:
    groceries = expense(api, 5000)
    refund_food(api, 4000)
    paid = payment(api, 3000)

    answer = choose(api, paid, refund_of=groceries)

    assert answer.status_code == 409
    assert answer.json()["detail"] == (
        "En Alimentación quedan 10,00 € gastados en noviembre de 2026: no cabe un "
        "reembolso de 30,00 €."
    )
    assert spent(api) == 1000


def test_only_money_in_refunds_a_category_and_only_an_expense_one(
    api: TestClient,
) -> None:
    groceries = expense(api, 5000)
    paid = payment(api, 1000)

    out = choose(api, groceries, refund_category="Ocio")
    income = choose(api, paid, refund_category="Nómina")
    two = choose(api, paid, refund_category=FOOD, category="Otros ingresos")

    assert (out.status_code, out.json()["detail"]) == (
        409,
        "Solo una entrada de dinero puede ser un reembolso.",
    )
    assert (income.status_code, income.json()["detail"]) == (
        422,
        "No hay ninguna categoría de gasto «Nómina».",
    )
    assert two.status_code == 422


def test_linking_it_later_to_its_expense_moves_it_to_that_month_and_is_undone(
    api: TestClient,
) -> None:
    earlier = expense(api, 5000, day="2026-10-30")
    expense(api, 3000)
    paid = refund_food(api, 2000)
    assert (spent(api, "2026-10"), spent(api)) == (5000, 1000)

    linked = choose(api, paid, refund_of=earlier)

    assert (spent(api, "2026-10"), spent(api)) == (3000, 3000)
    undo = api.post(f"/api/changes/{linked.json()['change_id']}/undo")
    assert undo.status_code == 200, undo.text
    assert (spent(api, "2026-10"), spent(api)) == (5000, 1000)


def test_memory_proposes_it_again_for_that_contact_and_amount(
    api: TestClient, capture: Capture
) -> None:
    expense(api, 5000)
    choose(api, bizum(capture, "20,00"), refund_category=FOOD)

    again = movement(api, bizum(capture, "20,00"))

    assert again["status"] == "pending"
    assert again["splits"] == [
        {"amount_cents": 2000, "kind": "refund", "category": FOOD, "refund_of": None}
    ]
    assert again["proposal"]["basis"] == "contact_memory"
    assert again["proposal"]["reason"] == (
        "La última vez que te pagó este importe fue un reembolso de Alimentación."
    )
    assert spent(api) == 1000
    # A third one no longer fits: it is not proposed there.
    third = movement(api, bizum(capture, "20,00"))
    assert third["splits"][0]["category"] != FOOD


def test_the_owner_displaces_a_proposal_but_not_a_confirmed_refund(
    api: TestClient, capture: Capture
) -> None:
    expense(api, 5000)
    first = bizum(capture, "20,00")
    choose(api, first, refund_category=FOOD)
    proposed = bizum(capture, "20,00")
    paid = payment(api, 3000)

    answer = choose(api, paid, refund_category=FOOD)

    assert answer.status_code == 200, answer.text
    assert spent(api) == 0
    assert movement(api, first)["splits"][0]["category"] == FOOD
    assert movement(api, proposed)["splits"][0]["category"] != FOOD
    undo = api.post(f"/api/changes/{answer.json()['change_id']}/undo")
    assert undo.status_code == 200, undo.text
    assert movement(api, proposed)["splits"][0]["category"] == FOOD


def test_what_an_expense_has_left_to_split_is_what_its_category_has(
    api: TestClient,
) -> None:
    groceries = expense(api, 5000)
    refund_food(api, 4000)
    paid = payment(api, 3000)

    split = api.get(
        f"/api/movements/{paid}/refund-candidates", params={"ticked": groceries}
    ).json()

    assert split["candidates"][0]["remaining_cents"] == 1000
    assert [p["amount_cents"] for p in split["parts"]] == [1000, 2000]


def test_in_the_flats_category_it_lowers_what_the_flat_paid(api: TestClient) -> None:
    expense(api, 5000, "Piso")
    paid = payment(api, 2000)

    assert choose(api, paid, refund_category="Piso").status_code == 200

    flat = api.get("/api/assets").json()["assets"][0]["id"]
    month = api.get(f"/api/assets/{flat}/month", params={"month": "2026-11"}).json()
    assert (month["collected_cents"], month["paid_cents"]) == (0, 3000)
    assert [
        (p["name"], p["cents"], p["cost_cents"], p["refunded_cents"])
        for p in month["paid"]
    ] == [
        ("Compra", 5000, 5000, 0),
        ("Recibido", -2000, 0, 2000),
    ]
    assert api.get("/api/inbox").json()["month"] == {
        "month": "2026-11",
        "expenses_cents": 0,
        "income_cents": -3000,
    }


def test_the_movements_of_the_category_include_its_refunds(api: TestClient) -> None:
    groceries = expense(api, 5000)
    paid = refund_food(api, 2000)

    found = api.get("/api/movements", params={"category": FOOD}).json()

    assert [m["id"] for m in found] == [paid, groceries]


def test_what_is_still_to_review_is_never_more_than_what_is_spent(
    api: TestClient, capture: Capture
) -> None:
    pending = capture(
        "Openbank info: pago con tu tarjeta **0000 el 03/11 13:45 por 50,00 EUR en "
        "TIENDA EJEMPLO ES."
    ).json()["movement_id"]
    category = movement(api, pending)["splits"][0]["category"]
    choose(api, payment(api, 2000), refund_category=category)

    budget = api.get("/api/budget", params={"month": "2026-11"}).json()

    row = next(c for c in budget["categories"] if c["category"] == category)
    assert (row["spent_cents"], row["net_to_review_cents"]) == (3000, 3000)
