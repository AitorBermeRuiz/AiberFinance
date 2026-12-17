import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from conftest import CAPTURE_TOKEN, DEMO_STARTUP_DATA, Clock, FakeAI
from fastapi.testclient import TestClient
from test_managing_expense_rules import add_rule
from test_proposing_an_incoming_payment import Capture, expect_back, purchase

from aiberfinance.api import create_app

TENANT = "Ana López G."
RENT: dict[str, Any] = {"kind": "income", "asset": "Piso Ejemplo"}
PAYBACK: dict[str, Any] = {
    "category": None,
    "kind": "refund",
    "amount_cents": 999,
    "refund_merchant": "PLATAFORMA EJEMPLO",
}


@pytest.fixture
def api(
    store_path: Path, tmp_path: Path, ai: FakeAI, clock: Clock
) -> Iterator[TestClient]:
    """The demo service with an expense category of its made-up asset."""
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


def bizum(capture: Capture, amount: str, contact: str = TENANT) -> int:
    """A made-up Bizum received today for amount ('650,00'); its id."""
    notice = f"Has recibido un Bizum de {amount}  EUR de {contact} por Alquiler"
    movement_id: int = capture(notice).json()["movement_id"]
    return movement_id


def movement(api: TestClient, movement_id: int) -> dict[str, Any]:
    """As a list of movements gives it: without what only the detail adds."""
    answer: dict[str, Any] = api.get(f"/api/movements/{movement_id}").json()
    return {k: v for k, v in answer.items() if k not in ("statement_line", "refunds")}


def inbox(api: TestClient) -> list[int]:
    return [m["id"] for m in api.get("/api/inbox").json()["movements"]]


def income(cents: int, category: str) -> dict[str, Any]:
    return {
        "amount_cents": cents,
        "kind": "income",
        "category": category,
        "refund_of": None,
    }


def refund(cents: int, expense: int) -> dict[str, Any]:
    return {
        "amount_cents": cents,
        "kind": "refund",
        "category": None,
        "refund_of": expense,
    }


def test_an_income_rule_confirms_the_payment_in_its_category_with_its_asset(
    api: TestClient, capture: Capture, ai: FakeAI, store_path: Path
) -> None:
    add_rule(api, TENANT, "Rentas", **RENT)

    payment = bizum(capture, "650,00")

    rent = movement(api, payment)
    assert rent["status"] == "confirmed"
    assert rent["splits"] == [income(65000, "Rentas")]
    assert rent["proposal"] == {
        "basis": "rule",
        "reason": "Una regla tuya lo pone en Rentas.",
        "alternative": None,
    }
    assert inbox(api) == []
    assert ai.refund_questions == []  # a rule confirms it alone: the AI is not asked
    # The asset is not in the API yet (milestone 5): read where the store keeps it.
    with sqlite3.connect(store_path) as store:
        assets = store.execute(
            "SELECT a.name FROM split s JOIN asset a ON a.id = s.asset_id "
            "WHERE s.movement_id = ? UNION ALL "
            "SELECT a.name FROM proposal p JOIN asset a ON a.id = p.asset_id "
            "WHERE p.movement_id = ?",
            (payment, payment),
        ).fetchall()
    assert assets == [("Piso Ejemplo",), ("Piso Ejemplo",)]


def test_a_rule_with_the_amount_beats_one_with_only_the_contact(
    api: TestClient, capture: Capture
) -> None:
    add_rule(api, TENANT, "Rentas", **RENT)
    add_rule(api, "ana lópez g.", "Nómina", kind="income", amount_cents=2500)

    payment = bizum(capture, "25,00")

    assert movement(api, payment)["splits"] == [income(2500, "Nómina")]
    assert movement(api, payment)["status"] == "confirmed"


def test_a_rule_with_an_amount_never_applies_to_another_amount(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    add_rule(api, TENANT, "Nómina", kind="income", amount_cents=2500)

    payment = bizum(capture, "31,40")

    other = movement(api, payment)
    assert other["status"] == "pending"
    assert other["splits"] == [income(3140, "Otros ingresos")]
    assert other["proposal"]["basis"] == "fallback"
    assert inbox(api) == [payment]
    assert len(ai.refund_questions) == 1  # no rule confirms it: the AI is asked


def test_a_refund_rule_confirms_the_refund_of_the_latest_expense_at_its_merchant(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    purchase(capture, "31/10", "9,99", "PLATAFORMA EJEMPLO ES")
    latest = purchase(capture, "02/11", "9,99", "PLATAFORMA EJEMPLO ES")
    purchase(capture, "04/11", "31,40", "BAR EJEMPLO ES")  # later, elsewhere
    add_rule(api, TENANT, **PAYBACK)

    payment = bizum(capture, "9,99")

    payback = movement(api, payment)
    assert payback["status"] == "confirmed"
    assert payback["splits"] == [refund(999, latest)]
    assert payback["proposal"] == {
        "basis": "rule",
        "reason": "Reembolso de PLATAFORMA EJEMPLO ES del 02/11: una regla tuya lo "
        "devuelve a ese comercio.",
        "alternative": None,
    }
    assert payment not in inbox(api)
    assert ai.refund_questions == []


WAITING = {
    "basis": "rule_waiting",
    "reason": "Una regla tuya lo paga al próximo gasto en PLATAFORMA EJEMPLO, que aún "
    "no ha llegado.",
    "alternative": None,
}


def test_a_refund_rule_waits_for_its_expense_and_pays_it_back_when_it_arrives(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    add_rule(api, TENANT, **PAYBACK)
    first = bizum(capture, "9,99")
    second = bizum(capture, "9,99")

    waiting = movement(api, first)
    assert waiting["status"] == "pending"
    assert waiting["splits"] == [income(999, "Otros ingresos")]
    assert waiting["proposal"] == WAITING
    assert inbox(api) == [first, second]
    assert len(ai.refund_questions) == 2  # waiting, no rule confirms it: AI asked

    expense = purchase(capture, "05/11", "9,99", "PLATAFORMA EJEMPLO ES")

    paid = movement(api, first)
    assert paid["status"] == "confirmed"
    assert paid["splits"] == [refund(999, expense)]
    assert paid["proposal"] == {
        "basis": "rule",
        "reason": "Reembolso de PLATAFORMA EJEMPLO ES del 05/11: una regla tuya lo "
        "devuelve a ese comercio.",
        "alternative": None,
    }
    # The expense had room for one: the second keeps waiting for the next.
    assert movement(api, second)["proposal"] == WAITING
    assert inbox(api) == [second, expense]
    assert movement(api, expense)["refunded_cents"] == 999
    change = api.get("/api/changes").json()["changes"][0]
    assert change["summary"] == (
        "Reembolso de PLATAFORMA EJEMPLO ES 9,99 € del 05/11 en Otros por una regla "
        "tuya."
    )

    assert api.post(f"/api/changes/{change['id']}/undo").status_code == 200
    assert movement(api, first) == waiting
    assert inbox(api) == [first, second, expense]
    assert movement(api, expense)["refunded_cents"] == 0


def test_a_waiting_payment_that_does_not_fit_lets_a_later_one_that_fits_be_paid_back(
    api: TestClient, capture: Capture
) -> None:
    friend = "Luis Pérez M."
    add_rule(api, TENANT, **PAYBACK | {"amount_cents": 1540})
    add_rule(api, friend, **PAYBACK | {"amount_cents": 520})
    too_big = bizum(capture, "15,40")
    fits = bizum(capture, "5,20", contact=friend)

    expense = purchase(capture, "05/11", "10,60", "PLATAFORMA EJEMPLO ES")

    assert movement(api, fits)["status"] == "confirmed"
    assert movement(api, fits)["splits"] == [refund(520, expense)]
    assert movement(api, too_big)["proposal"]["basis"] == "rule_waiting"
    assert inbox(api) == [too_big, expense]
    assert movement(api, expense)["refunded_cents"] == 520


def test_an_expected_refund_of_the_rules_asset_is_settled_first_and_the_rest_is_the_rule(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    add_rule(api, TENANT, "Rentas", **RENT)
    power = purchase(capture, "15/10", "62,00", "LUZ EJEMPLO ES")
    water = purchase(capture, "01/11", "21,30", "AGUA EJEMPLO ES")
    dinner = purchase(capture, "02/11", "40,10", "RESTAURANTE EJEMPLO ES")
    for expense in (power, water):
        api.put(f"/api/movements/{expense}/splits", json={"category": "Piso"})
    expect_back(api, power, 3000)
    expect_back(api, water, 2000)
    expect_back(api, dinner, 4010)  # not of the asset: the rule leaves it

    payment = bizum(capture, "650,00")

    rent = movement(api, payment)
    assert rent["status"] == "pending"
    assert rent["splits"] == [
        refund(3000, power),
        refund(2000, water),
        income(60000, "Rentas"),
    ]
    assert rent["proposal"] == {
        "basis": "rule_expected",
        "reason": "Una regla tuya lo pone en Rentas tras saldar lo que quedaba por "
        "cobrar de los gastos de su origen.",
        "alternative": None,
    }
    assert inbox(api) == [dinner, payment]
    assert len(ai.refund_questions) == 1  # pending: the AI is asked
    assert [movement(api, e)["owed_cents"] for e in (power, water, dinner)] == [
        0,
        0,
        4010,
    ]


def test_an_expense_of_the_asset_in_two_splits_is_settled_once(
    api: TestClient, capture: Capture, store_path: Path
) -> None:
    add_rule(api, TENANT, "Rentas", **RENT)
    repair = purchase(capture, "20/10", "100,00", "FERRETERIA EJEMPLO ES")
    api.put(f"/api/movements/{repair}/splits", json={"category": "Piso"})
    expect_back(api, repair, 3000)
    # No API splits an expense yet; the store holds it in two parts of the asset.
    with sqlite3.connect(store_path) as store:
        store.execute(
            "UPDATE split SET amount_cents = 6000 WHERE movement_id = ?", (repair,)
        )
        store.execute(
            "INSERT INTO split (movement_id, amount_cents, kind, category_id) "
            "SELECT ?, 4000, 'expense', id FROM category WHERE name = 'Piso'",
            (repair,),
        )

    payment = bizum(capture, "650,00")

    assert movement(api, payment)["splits"] == [
        refund(3000, repair),
        income(62000, "Rentas"),
    ]
    assert movement(api, repair)["owed_cents"] == 0


def test_expected_refunds_that_take_the_whole_payment_leave_no_income(
    api: TestClient, capture: Capture
) -> None:
    add_rule(api, TENANT, "Rentas", **RENT)
    roof = purchase(capture, "20/10", "800,00", "REFORMAS EJEMPLO ES")
    api.put(f"/api/movements/{roof}/splits", json={"category": "Piso"})
    expect_back(api, roof, 70000)

    payment = bizum(capture, "650,00")

    rent = movement(api, payment)
    assert rent["status"] == "pending"
    assert rent["splits"] == [refund(65000, roof)]
    assert rent["proposal"]["basis"] == "rule_expected"
    assert rent["proposal"]["reason"] == (
        "Una regla tuya lo usa para saldar lo que quedaba por cobrar de los gastos de "
        "su origen."
    )


def test_a_payment_waiting_for_a_deleted_refund_rule_says_it_goes_to_otros_ingresos(
    api: TestClient, capture: Capture
) -> None:
    rule = add_rule(api, TENANT, **PAYBACK)
    payment = bizum(capture, "9,99")

    assert api.delete(f"/api/rules/{rule}").status_code == 200

    waiting = movement(api, payment)
    assert waiting["splits"] == [income(999, "Otros ingresos")]
    assert waiting["proposal"]["reason"] == (
        "Lo esperaba una regla tuya que ya no existe: va a Otros ingresos."
    )
