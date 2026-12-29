from typing import Any

import test_proposing_an_incoming_payment_by_a_rule as by_a_rule
from fastapi.testclient import TestClient
from test_managing_expense_rules import add_rule
from test_proposing_an_incoming_payment import Capture, expect_back, purchase
from test_proposing_an_incoming_payment_by_a_rule import (
    PAYBACK,
    RENT,
    TENANT,
    bizum,
    income,
    movement,
    refund,
)

api = by_a_rule.api  # its fixture: the demo with an expense category of its asset
RENT_OF_650 = {**RENT, "category": "Rentas", "amount_cents": 65000}
CINEMA = PAYBACK | {"amount_cents": 1370, "refund_merchant": "CINES EJEMPLO"}


def create(api: TestClient, match_text: str, **fields: Any) -> Any:
    answer = api.post("/api/rules", json={"match_text": match_text} | fields)
    assert answer.status_code == 200, answer.text
    return answer.json()


def undo(api: TestClient, change_id: int) -> None:
    assert api.post(f"/api/changes/{change_id}/undo").status_code == 200


def test_a_new_income_rule_confirms_the_pending_payments_it_matches_only(
    api: TestClient, capture: Capture
) -> None:
    confirmed = bizum(capture, "650,00")
    api.post(f"/api/movements/{confirmed}/confirm")
    pending = bizum(capture, "650,00")
    other_contact = bizum(capture, "650,00", "Luis Pérez M.")
    other_amount = bizum(capture, "12,30")
    before = {
        m: movement(api, m) for m in (confirmed, pending, other_contact, other_amount)
    }

    answer = create(api, TENANT, **RENT_OF_650)

    rent = movement(api, pending)
    assert answer["confirmed"] == [rent]
    assert rent["status"] == "confirmed"
    assert rent["splits"] == [income(65000, "Rentas")]
    assert rent["proposal"] == {
        "basis": "rule",
        "reason": "Una regla tuya lo pone en Rentas.",
        "alternative": None,
    }
    for untouched in (confirmed, other_contact, other_amount):
        assert movement(api, untouched) == before[untouched]

    undo(api, answer["change_id"])
    assert {m: movement(api, m) for m in before} == before


def test_changing_a_rule_so_it_matches_confirms_its_pending_payments(
    api: TestClient, capture: Capture
) -> None:
    rule = add_rule(api, "Luis Pérez M.", "Rentas", kind="income", asset="Piso Ejemplo")
    pending = bizum(capture, "650,00")
    before = movement(api, pending)

    answer = api.patch(f"/api/rules/{rule}", json={"match_text": TENANT}).json()

    assert answer["confirmed"] == [movement(api, pending)]
    assert movement(api, pending)["splits"] == [income(65000, "Rentas")]
    undo(api, answer["change_id"])
    assert movement(api, pending) == before
    assert api.get("/api/rules").json()["rules"][0]["match_text"] == "Luis Pérez M."


def test_a_new_refund_rule_pays_back_the_latest_expense_at_its_merchant(
    api: TestClient, capture: Capture
) -> None:
    purchase(capture, "31/10", "9,99", "PLATAFORMA EJEMPLO ES")
    latest = purchase(capture, "02/11", "9,99", "PLATAFORMA EJEMPLO ES")
    bar = purchase(capture, "04/11", "31,40", "BAR EJEMPLO ES")
    pending = bizum(capture, "9,99", memo="-")
    before = movement(api, pending)
    assert before["splits"] == [refund(999, bar)]  # the search's, by itself

    answer = create(api, TENANT, **PAYBACK)

    payback = movement(api, pending)
    assert answer["confirmed"] == [payback]
    assert payback["status"] == "confirmed"
    assert payback["splits"] == [refund(999, latest)]
    assert payback["proposal"]["basis"] == "rule"
    assert movement(api, bar)["refunded_cents"] == 0
    undo(api, answer["change_id"])
    assert movement(api, pending) == before


def test_a_new_refund_rule_leaves_the_payment_pending_until_its_expense_arrives(
    api: TestClient, capture: Capture
) -> None:
    pending = bizum(capture, "9,99")
    before = movement(api, pending)

    answer = create(api, TENANT, **PAYBACK)

    assert answer["confirmed"] == []
    assert movement(api, pending) == before | {"proposal": by_a_rule.WAITING}
    expense = purchase(capture, "05/11", "9,99", "PLATAFORMA EJEMPLO ES")
    paid = movement(api, pending)
    assert (paid["status"], paid["splits"]) == ("confirmed", [refund(999, expense)])


def test_a_new_refund_rule_pays_back_the_earliest_expense_at_its_merchant_after_it(
    api: TestClient, capture: Capture
) -> None:
    pending = bizum(capture, "13,70")
    earliest = purchase(capture, "06/11", "13,70", "CINES EJEMPLO ES")
    purchase(capture, "07/11", "13,70", "CINES EJEMPLO ES")
    before = movement(api, pending)

    answer = create(api, TENANT, **CINEMA)

    payback = movement(api, pending)
    assert answer["confirmed"] == [payback]
    assert payback["status"] == "confirmed"
    assert payback["splits"] == [refund(1370, earliest)]
    assert payback["proposal"]["basis"] == "rule"
    undo(api, answer["change_id"])
    assert movement(api, pending) == before


def test_a_new_refund_rule_with_no_expense_takes_the_payment_off_another_expense(
    api: TestClient, capture: Capture
) -> None:
    groceries = purchase(capture, "03/11", "47,60", "SUPERMERCADO EJEMPLO ES")
    pending = bizum(capture, "13,70", memo="-")
    before = (movement(api, pending), movement(api, groceries))
    assert before[0]["splits"] == [refund(1370, groceries)]  # the search's

    answer = create(api, TENANT, **CINEMA)

    waiting = movement(api, pending)
    assert answer["confirmed"] == []
    assert waiting["status"] == "pending"
    assert waiting["splits"] == [income(1370, "Otros ingresos")]
    assert waiting["proposal"] == {
        "basis": "rule_waiting",
        "reason": "Una regla tuya lo paga al próximo gasto en CINES EJEMPLO, que aún "
        "no ha llegado.",
        "alternative": None,
    }
    assert movement(api, groceries)["refunded_cents"] == 0
    undo(api, answer["change_id"])
    assert (movement(api, pending), movement(api, groceries)) == before


def test_a_new_income_rule_settles_its_assets_expected_refund_first_pending(
    api: TestClient, capture: Capture
) -> None:
    power = purchase(capture, "15/10", "62,00", "LUZ EJEMPLO ES")
    api.put(f"/api/movements/{power}/splits", json={"category": "Piso"})
    expect_back(api, power, 3000)
    pending = bizum(capture, "650,00")
    before = movement(api, pending)

    answer = create(api, TENANT, **RENT_OF_650)

    assert answer["confirmed"] == []
    rent = movement(api, pending)
    assert rent["status"] == "pending"
    assert rent["splits"] == [refund(3000, power), income(62000, "Rentas")]
    assert rent["proposal"]["basis"] == "rule_expected"
    undo(api, answer["change_id"])
    assert movement(api, pending) == before
    assert movement(api, power)["owed_cents"] == 3000
