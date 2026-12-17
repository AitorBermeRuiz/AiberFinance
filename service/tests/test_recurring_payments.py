"""Recurring payments: marked from an expense or added by hand, expected month by month."""

import sqlite3
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx2
import pytest
from conftest import CAPTURE_TOKEN, CARD_PURCHASE, DEMO_STARTUP_DATA, Clock, FakeAI
from fastapi.testclient import TestClient

from aiberfinance.api import create_app

Capture = Callable[..., httpx2.Response]
# The tests' day is 5 November 2026; CARD_PURCHASE is 12,40 EUR on the 3rd.
MERCHANT = "SUPERMERCADO EJEMPLO ES"


@pytest.fixture
def api(
    store_path: Path, tmp_path: Path, ai: FakeAI, clock: Clock
) -> Iterator[TestClient]:
    """The demo service with the flat's expense category, Piso."""
    startup = tmp_path / "startup.sql"
    startup.write_text(
        DEMO_STARTUP_DATA.read_text("utf-8")
        + "INSERT INTO category (name, kind, description, asset_id) VALUES "
        "('Piso', 'expense', 'Lo que paga el piso alquilado.', "
        "(SELECT id FROM asset WHERE name = 'Piso Ejemplo'));",
        encoding="utf-8",
    )
    app = create_app(
        store_path,
        capture_token=CAPTURE_TOKEN,
        startup_data=startup,
        now=lambda: clock.now,
        ai=ai,
    )
    with TestClient(app) as client:
        yield client


def purchase(capture: Capture, day: str, merchant: str, amount: str) -> int:
    notice = (
        CARD_PURCHASE.replace("03/11", day)
        .replace(MERCHANT, merchant)
        .replace("12,40", amount)
    )
    return int(capture(notice).json()["movement_id"])


def mark(api: TestClient, movement_id: int, frequency: str = "monthly") -> Any:
    answer = api.post(
        f"/api/movements/{movement_id}/recurring", json={"frequency": frequency}
    )
    assert answer.status_code == 200, answer.text
    return answer.json()


def add(api: TestClient, **fields: Any) -> Any:
    body = {
        "match_text": "GIMNASIO EJEMPLO",
        "display_name": "Gimnasio",
        "amount_cents": 3500,
        "frequency": "monthly",
        "day": 10,
        "category": "Ocio",
        "account": "Openbank",
    } | fields
    answer = api.post("/api/recurring", json=body)
    assert answer.status_code == 200, answer.text
    return answer.json()


def recurring(api: TestClient, month: str) -> dict[str, Any]:
    answer = api.get("/api/recurring", params={"month": month})
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body


def test_an_expense_marked_monthly_arrived_this_month_and_is_expected_the_next(
    api: TestClient, capture: Capture
) -> None:
    movement_id = purchase(capture, "03/11", "SUSCRIPCION EJEMPLO ES", "12,47")

    mark(api, movement_id)

    (arrived,) = recurring(api, "2026-11")["payments"]
    assert arrived | {"id": 0} == {
        "id": 0,
        "display_name": "SUSCRIPCION EJEMPLO",
        "frequency": "monthly",
        "month": None,
        "day": 3,
        "amount_cents": 1247,
        "category": "Otros",
        "account": "Openbank",
        "flat": False,
        "status": "arrived",
        "arrival_day": 3,
        "previous_amount_cents": None,
    }
    (expected,) = recurring(api, "2026-12")["payments"]
    assert (expected["status"], expected["day"], expected["arrival_day"]) == (
        "expected",
        3,
        None,
    )


def test_a_payment_is_not_expected_before_the_month_it_was_first_seen(
    api: TestClient, capture: Capture
) -> None:
    mark(api, purchase(capture, "03/11", "SUSCRIPCION EJEMPLO ES", "12,47"))

    assert recurring(api, "2026-10")["payments"] == []


def test_marking_an_expense_whose_merchant_has_a_rule_adds_the_frequency_to_it(
    api: TestClient, capture: Capture
) -> None:
    api.post("/api/rules", json={"match_text": "SUSCRIPCION", "category": "Ocio"})
    movement_id = purchase(capture, "03/11", "SUSCRIPCION EJEMPLO ES", "12,47")

    mark(api, movement_id)

    (rule,) = api.get("/api/rules").json()["rules"]
    assert (rule["match_text"], rule["frequency"]) == ("SUSCRIPCION", "monthly")
    (payment,) = recurring(api, "2026-12")["payments"]
    assert payment["category"] == "Ocio"


def test_a_payment_added_in_a_month_is_expected_from_it_and_never_before(
    api: TestClient,
) -> None:
    add(api)

    assert recurring(api, "2026-10")["payments"] == []
    for month in ("2026-11", "2026-12", "2027-03"):
        (payment,) = recurring(api, month)["payments"]
        assert (payment["display_name"], payment["status"]) == ("Gimnasio", "expected")


def test_a_charge_from_the_merchant_fulfils_the_month_and_the_amount_follows_it(
    api: TestClient, capture: Capture
) -> None:
    add(api)

    purchase(capture, "04/11", "GIMNASIO EJEMPLO CIUDAD ES", "36,00")

    (payment,) = recurring(api, "2026-11")["payments"]
    assert (payment["status"], payment["arrival_day"], payment["amount_cents"]) == (
        "arrived",
        4,
        3600,
    )
    (next_month,) = recurring(api, "2026-12")["payments"]
    assert (next_month["status"], next_month["day"], next_month["amount_cents"]) == (
        "expected",
        4,
        3600,
    )


def test_a_yearly_payment_is_expected_only_in_its_month_and_out_of_the_monthly_totals(
    api: TestClient,
) -> None:
    add(api, display_name="Seguro", frequency="yearly", month=11, amount_cents=9000)

    november = recurring(api, "2026-11")
    assert november["payments"] == []
    (yearly,) = november["yearly"]
    assert (yearly["display_name"], yearly["month"], yearly["status"]) == (
        "Seguro",
        11,
        "expected",
    )
    assert november["totals"] == {"personal_cents": 0, "flat_cents": 0}
    assert recurring(api, "2026-12")["yearly"][0]["status"] is None


def test_the_monthly_totals_split_personal_and_flat(api: TestClient) -> None:
    add(api)
    add(
        api,
        match_text="COMUNIDAD EJEMPLO",
        display_name="Comunidad",
        category="Piso",
        amount_cents=5000,
        day=1,
    )

    body = recurring(api, "2026-11")

    assert body["totals"] == {"personal_cents": 3500, "flat_cents": 5000}
    assert [p["display_name"] for p in body["payments"]] == ["Comunidad", "Gimnasio"]
    assert [p["flat"] for p in body["payments"]] == [True, False]


def test_an_expected_payment_leaves_no_trace_in_any_figure(api: TestClient) -> None:
    figures = ("/api/inbox", "/api/summary", "/api/reconciliation")
    before = [api.get(path).json() for path in figures]
    spent = [c["spent_cents"] for c in api.get("/api/budget").json()["categories"]]

    add(api)

    assert [api.get(path).json() for path in figures] == before
    # The budget shows it apart (as expected), never as spent.
    assert [
        c["spent_cents"] for c in api.get("/api/budget").json()["categories"]
    ] == spent


def test_a_movement_classified_by_a_recurring_payments_rule_carries_the_mark(
    api: TestClient, capture: Capture
) -> None:
    add(api)
    charge = purchase(capture, "04/11", "GIMNASIO EJEMPLO CIUDAD ES", "35,00")
    other = purchase(capture, "04/11", "BAR EJEMPLO ES", "3,15")

    assert api.get(f"/api/movements/{charge}").json()["recurring"] is True
    assert api.get(f"/api/movements/{other}").json()["recurring"] is False


def test_a_payment_is_edited(api: TestClient) -> None:
    payment_id = add(api)["rule"]["id"]

    answer = api.patch(
        f"/api/recurring/{payment_id}",
        json={"display_name": "Gym", "day": 12, "amount_cents": 4000},
    )

    assert answer.status_code == 200, answer.text
    (payment,) = recurring(api, "2026-11")["payments"]
    assert (payment["display_name"], payment["day"], payment["amount_cents"]) == (
        "Gym",
        12,
        4000,
    )


def test_deleting_the_rule_ends_the_payment_and_undo_brings_it_back(
    api: TestClient,
) -> None:
    payment_id = add(api)["rule"]["id"]

    deleted = api.delete(f"/api/rules/{payment_id}").json()

    assert recurring(api, "2026-11")["payments"] == []
    api.post(f"/api/changes/{deleted['change_id']}/undo")
    assert len(recurring(api, "2026-11")["payments"]) == 1


def test_marking_is_undone(api: TestClient, capture: Capture) -> None:
    movement_id = purchase(capture, "03/11", "SUSCRIPCION EJEMPLO ES", "12,47")
    change_id = mark(api, movement_id)["change_id"]

    api.post(f"/api/changes/{change_id}/undo")

    assert recurring(api, "2026-11")["payments"] == []


def test_an_expense_without_the_banks_text_cannot_be_marked(api: TestClient) -> None:
    entered = api.post(
        "/api/movements",
        json={
            "account": "Efectivo",
            "amount_cents": -500,
            "date": "2026-11-04",
            "memo": "Café",
            "category": "Ocio",
        },
    ).json()

    answer = api.post(
        f"/api/movements/{entered['id']}/recurring", json={"frequency": "monthly"}
    )

    assert answer.status_code == 409


def test_a_yearly_payment_needs_its_month(api: TestClient) -> None:
    answer = api.post(
        "/api/recurring",
        json={
            "match_text": "SEGURO EJEMPLO",
            "amount_cents": 9000,
            "frequency": "yearly",
            "day": 5,
            "category": "Otros",
            "account": "Openbank",
        },
    )

    assert answer.status_code == 422


def test_a_charge_another_more_specific_rule_classified_is_not_this_payments(
    api: TestClient, capture: Capture
) -> None:
    add(api, match_text="GIMNASIO", display_name="Gimnasio")
    api.post("/api/rules", json={"match_text": "GIMNASIO EJEMPLO", "category": "Hogar"})

    charge = purchase(capture, "04/11", "GIMNASIO EJEMPLO CIUDAD ES", "35,00")

    assert api.get(f"/api/movements/{charge}").json()["recurring"] is False
    (payment,) = recurring(api, "2026-11")["payments"]
    assert payment["status"] == "expected"


def test_marking_again_keeps_the_month_the_payment_started(
    api: TestClient, capture: Capture
) -> None:
    mark(api, purchase(capture, "03/11", "SUSCRIPCION EJEMPLO ES", "12,47"))
    earlier = purchase(capture, "02/10", "SUSCRIPCION EJEMPLO ES", "12,47")

    mark(api, earlier)

    assert recurring(api, "2026-10")["payments"] == []


def test_editing_a_payment_keeps_the_month_it_stopped(
    api: TestClient, store_path: Path
) -> None:
    payment_id = add(api)["rule"]["id"]
    with sqlite3.connect(store_path) as connection:
        connection.execute("UPDATE rule SET until_month = '2026-12'")

    api.patch(f"/api/recurring/{payment_id}", json={"day": 12})

    assert recurring(api, "2026-12")["payments"] == []


def test_an_expense_without_its_split_is_no_charge_and_has_no_mark(
    api: TestClient, capture: Capture, store_path: Path
) -> None:
    add(api)
    charge = purchase(capture, "04/11", "GIMNASIO EJEMPLO CIUDAD ES", "35,00")
    with sqlite3.connect(store_path) as connection:
        connection.execute("DELETE FROM split WHERE movement_id = ?", (charge,))

    assert api.get(f"/api/movements/{charge}").json()["recurring"] is False
    (payment,) = recurring(api, "2026-11")["payments"]
    assert payment["status"] == "expected"


def test_a_changed_amount_shows_the_previous_one_and_the_next_month_follows_it(
    api: TestClient, capture: Capture
) -> None:
    add(api, amount_cents=2990)

    purchase(capture, "04/11", "GIMNASIO EJEMPLO CIUDAD ES", "31,45")

    (payment,) = recurring(api, "2026-11")["payments"]
    assert (payment["amount_cents"], payment["previous_amount_cents"]) == (3145, 2990)
    (next_month,) = recurring(api, "2026-12")["payments"]
    assert (next_month["amount_cents"], next_month["previous_amount_cents"]) == (
        3145,
        None,
    )


def test_an_unchanged_amount_has_no_previous_one(
    api: TestClient, capture: Capture
) -> None:
    add(api, amount_cents=3500)

    purchase(capture, "04/11", "GIMNASIO EJEMPLO CIUDAD ES", "35,00")

    (payment,) = recurring(api, "2026-11")["payments"]
    assert payment["previous_amount_cents"] is None


def test_a_charge_of_another_amount_does_not_fulfil_an_exact_amount_rule(
    api: TestClient, capture: Capture
) -> None:
    api.post(
        "/api/rules",
        json={"match_text": "SUSCRIPCION", "category": "Ocio", "amount_cents": 2990},
    )
    mark(api, purchase(capture, "03/10", "SUSCRIPCION EJEMPLO ES", "29,90"))

    changed = purchase(capture, "04/11", "SUSCRIPCION EJEMPLO ES", "31,45")

    movement = api.get(f"/api/movements/{changed}").json()
    assert movement["status"] == "pending"
    (payment,) = recurring(api, "2026-11")["payments"]
    assert (payment["status"], payment["amount_cents"]) == ("expected", 2990)


def test_a_charge_just_before_a_month_boundary_fulfils_the_month_it_was_due_in(
    api: TestClient, capture: Capture
) -> None:
    add(api, day=1)

    charge = purchase(capture, "29/10", "GIMNASIO EJEMPLO CIUDAD ES", "35,00")

    (november,) = recurring(api, "2026-11")["payments"]
    assert (november["status"], november["arrival_day"]) == ("arrived", 29)
    assert api.get(f"/api/movements/{charge}").json()["date"] == "2026-10-29"
    assert recurring(api, "2026-12")["payments"][0]["status"] == "expected"


def test_a_charge_far_from_the_due_day_fulfils_only_its_own_month(
    api: TestClient, capture: Capture
) -> None:
    add(api, day=1)

    purchase(capture, "20/10", "GIMNASIO EJEMPLO CIUDAD ES", "35,00")

    (november,) = recurring(api, "2026-11")["payments"]
    assert november["status"] == "expected"


def test_a_second_charge_in_a_month_leaves_the_row_describing_the_first(
    api: TestClient, capture: Capture
) -> None:
    add(api, day=1, account="Openbank")
    purchase(capture, "03/11", "GIMNASIO EJEMPLO CIUDAD ES", "35,00")

    purchase(capture, "04/11", "GIMNASIO EJEMPLO CIUDAD ES", "42,00")

    body = recurring(api, "2026-11")
    (payment,) = body["payments"]
    assert (payment["arrival_day"], payment["day"], payment["amount_cents"]) == (
        3,
        3,
        3500,
    )
    assert payment["previous_amount_cents"] is None
    assert body["totals"]["personal_cents"] == 3500


def test_a_yearly_payment_is_expected_from_the_first_of_its_month(
    api: TestClient,
) -> None:
    add(api, frequency="yearly", month=12, amount_cents=9000, day=20)

    assert recurring(api, "2026-11")["yearly"][0]["status"] is None
    assert recurring(api, "2026-12")["yearly"][0]["status"] == "expected"
