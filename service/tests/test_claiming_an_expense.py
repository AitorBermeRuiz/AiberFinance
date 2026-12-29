import pytest
from conftest import FakeAI
from fastapi.testclient import TestClient
from test_applying_a_new_income_or_refund_rule import create, undo
from test_proposing_an_incoming_payment import Capture, purchase
from test_proposing_an_incoming_payment_by_a_rule import (
    PAYBACK,
    TENANT,
    bizum,
    income,
    movement,
    refund,
)
from test_splitting_an_incoming_payment import proposed_split, save_parts

LUIS = "Luis Pérez M."


def test_a_manual_refund_takes_priority_over_a_proposal_and_undo_restores_both(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    other = purchase(capture, "02/11", "9,00", "BAR EJEMPLO ES")
    dinner = purchase(capture, "04/11", "10,00", "RESTAURANTE EJEMPLO ES")
    ana = bizum(capture, "8,00", memo="-")
    luis = bizum(capture, "6,00", LUIS, "-")
    before = {m: movement(api, m) for m in (ana, luis, dinner, other)}
    assert before[ana]["splits"] == [refund(800, dinner)]
    assert before[luis]["splits"] == [refund(600, other)]
    ai.refund_questions.clear()

    answer = api.put(f"/api/movements/{luis}/splits", json={"refund_of": dinner})

    assert answer.status_code == 200
    assert movement(api, luis)["status"] == "confirmed"
    assert movement(api, luis)["splits"] == [refund(600, dinner)]
    assert movement(api, ana)["status"] == "pending"
    assert movement(api, ana)["splits"] == [refund(800, other)]
    assert movement(api, dinner)["remaining_cents"] == 400
    assert [q.contact for q in ai.refund_questions] == [TENANT]
    undo(api, answer.json()["change_id"])
    assert {m: movement(api, m) for m in before} == before


def test_a_fully_reserved_expense_can_be_chosen_in_a_split(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "04/11", "8,00", "RESTAURANTE EJEMPLO ES")
    ana = bizum(capture, "8,00")
    luis = bizum(capture, "6,00", LUIS)
    assert movement(api, luis)["splits"] == [income(600, "Otros ingresos")]
    [candidate] = proposed_split(api, luis)["candidates"]
    assert candidate["remaining_cents"] == 800
    preview = proposed_split(api, luis, ticked=[dinner])
    assert preview["parts"] == [
        {"refund_of": dinner, "amount_cents": 600, "category": None}
    ]
    assert save_parts(api, luis, preview["parts"]).status_code == 200
    assert movement(api, ana)["splits"] == [income(800, "Otros ingresos")]


def test_a_bad_second_part_or_a_confirmed_reservation_refuses_the_whole_claim(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    dinner = purchase(capture, "04/11", "10,37", "RESTAURANTE EJEMPLO ES")
    ana = bizum(capture, "8,00", memo="-")
    luis = bizum(capture, "6,00", LUIS, "-")
    ai.refund_questions.clear()
    for confirmed in (False, True):
        if confirmed:
            assert api.post(f"/api/movements/{ana}/confirm").status_code == 200
        history = api.get("/api/changes").json()
        before = {m: movement(api, m) for m in (ana, luis, dinner)}
        if confirmed:
            answer = api.put(
                f"/api/movements/{luis}/splits", json={"refund_of": dinner}
            )
            assert answer.status_code == 409
            assert answer.json() == {
                "detail": "A ese gasto le quedan 2,37 € por devolver: no cabe un "
                "reembolso de 6,00 €."
            }
        else:
            answer = save_parts(
                api,
                luis,
                [
                    {"refund_of": dinner, "amount_cents": 500},
                    {"refund_of": 999, "amount_cents": 100},
                ],
            )
            assert answer.status_code == 422
            assert answer.json() == {"detail": "No hay ningún gasto con ese número."}
        assert not ai.refund_questions
        assert api.get("/api/changes").json() == history
        assert {m: movement(api, m) for m in before} == before


@pytest.mark.parametrize("claim", ["arrival", "confirm", "rule"])
def test_even_a_claim_that_fits_rechecks_the_other_payment_once_and_is_reversible(
    api: TestClient, capture: Capture, ai: FakeAI, claim: str
) -> None:
    dinner = purchase(capture, "04/11", "14,00", "PLATAFORMA EJEMPLO ES")
    ana = bizum(capture, "8,00", memo="-")
    if claim != "arrival":
        luis = bizum(capture, "6,00", LUIS, "-")
    before = movement(api, ana)
    assert before["splits"] == [refund(800, dinner)]
    ai.refund_questions.clear()
    ai.refund = [(dinner, 600)]
    if claim == "arrival":
        luis = bizum(capture, "6,00", LUIS, "-")
    elif claim == "confirm":
        change = api.post(f"/api/movements/{luis}/confirm").json()
    else:
        change = create(api, LUIS, **(PAYBACK | {"amount_cents": 600}))

    assert [q.contact for q in ai.refund_questions] == (
        [LUIS, TENANT] if claim == "arrival" else [TENANT]
    )
    assert ai.refund_questions[-1].expenses[0].remaining_cents == 800
    assert movement(api, luis)["splits"] == [refund(600, dinner)]
    after = movement(api, ana)
    assert after["splits"] == [refund(600, dinner), income(200, "Otros ingresos")]
    if claim == "arrival":
        deleted = api.delete(f"/api/movements/{luis}").json()
        assert movement(api, ana) == before
        undo(api, deleted["change_id"])
        assert movement(api, ana) == after
    else:
        undo(api, change["change_id"])
        assert movement(api, ana) == before
        assert movement(api, luis)["status"] == "pending"
