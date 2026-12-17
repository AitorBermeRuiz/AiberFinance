from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from conftest import BIZUM_RECEIVED, CAPTURE_TOKEN, DEMO_STARTUP_DATA, Clock, FakeAI
from fastapi.testclient import TestClient
from test_managing_expense_rules import add_rule
from test_proposing_an_incoming_payment import Capture, purchase
from test_proposing_an_incoming_payment_by_a_rule import RENT, TENANT, bizum

from aiberfinance.api import create_app

# ADR 0006: the flat's expenses are out of the month's expenses and the budget, and its
# result (rent minus what it paid) is in the month's income. A category that counts in
# nothing is out of every figure.


@pytest.fixture
def api(
    store_path: Path, tmp_path: Path, ai: FakeAI, clock: Clock
) -> Iterator[TestClient]:
    """The demo service with the flat's expense category and one that counts in nothing."""
    startup = tmp_path / "startup.sql"
    startup.write_text(
        DEMO_STARTUP_DATA.read_text("utf-8")
        + "INSERT INTO category (name, kind, description, asset_id) VALUES "
        "('Piso', 'expense', 'Lo que paga el piso alquilado.', "
        "(SELECT id FROM asset WHERE name = 'Piso Ejemplo'));"
        "INSERT INTO category (name, kind, description, counts_in_totals) VALUES "
        "('Fianza', 'expense', 'La fianza que se guarda y se devuelve.', 0);",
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


def in_category(
    api: TestClient, capture: Capture, amount: str, merchant: str, category: str
) -> int:
    """A made-up card purchase of 4 November, put in category; its id."""
    movement_id = purchase(capture, "04/11", amount, merchant)
    answer = api.put(
        f"/api/movements/{movement_id}/splits", json={"category": category}
    )
    assert answer.status_code == 200, answer.text
    return movement_id


def budget(api: TestClient) -> dict[str, int]:
    categories = api.get("/api/budget", params={"month": "2026-11"}).json()[
        "categories"
    ]
    return {row["category"]: row["spent_cents"] for row in categories}


def month(api: TestClient) -> dict[str, Any]:
    totals: dict[str, Any] = api.get("/api/inbox").json()["month"]
    return totals


def test_a_category_that_counts_in_nothing_is_out_of_the_budget(
    api: TestClient, capture: Capture
) -> None:
    in_category(api, capture, "300,00", "INMOBILIARIA EJEMPLO ES", "Fianza")
    in_category(api, capture, "12,40", "LIBRERIA EJEMPLO ES", "Formación")

    assert "Fianza" not in budget(api)
    assert sum(budget(api).values()) == month(api)["expenses_cents"] == 1240


def test_the_flats_category_is_out_of_the_budget(
    api: TestClient, capture: Capture
) -> None:
    in_category(api, capture, "210,00", "AYUNTAMIENTO EJEMPLO ES", "Piso")
    in_category(api, capture, "12,40", "LIBRERIA EJEMPLO ES", "Formación")

    assert "Piso" not in budget(api)
    assert sum(budget(api).values()) == month(api)["expenses_cents"] == 1240


def test_the_months_income_adds_the_flats_result_net_of_its_refunds(
    api: TestClient, capture: Capture
) -> None:
    add_rule(api, TENANT, "Rentas", **RENT)
    bizum(capture, "650,00")  # the rent
    power = in_category(api, capture, "62,00", "LUZ EJEMPLO ES", "Piso")
    payback = bizum(capture, "17,30", "Luis Pérez M.")
    api.put(f"/api/movements/{payback}/splits", json={"refund_of": power})

    assert month(api) == {
        "month": "2026-11",
        "expenses_cents": 0,
        "income_cents": 65000 - (6200 - 1730),
    }


def test_a_flat_result_below_zero_lowers_the_months_income(
    api: TestClient, capture: Capture
) -> None:
    income = capture(BIZUM_RECEIVED).json()["movement_id"]  # 25,00 in Otros ingresos
    api.post(f"/api/movements/{income}/confirm")  # else the next expense claims it
    in_category(api, capture, "210,00", "AYUNTAMIENTO EJEMPLO ES", "Piso")

    assert month(api)["income_cents"] == 2500 - 21000
