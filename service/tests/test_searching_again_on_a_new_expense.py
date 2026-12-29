import pytest
from conftest import BIZUM_RECEIVED, CAPTURE_TOKEN, FakeAI
from fastapi.testclient import TestClient
from test_entering_a_movement_by_hand import enter
from test_managing_expense_rules import add_rule
from test_proposing_an_incoming_payment import Capture, purchase
from test_proposing_an_incoming_payment_by_a_rule import (
    PAYBACK,
    TENANT,
    bizum,
    income,
    movement,
    refund,
)


def test_a_late_notice_replaces_the_proposal_and_its_ai_alternative_and_undo_restores_both(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    old = purchase(capture, "04/11", "30,14", "BAR EJEMPLO ES")
    ai.refund = [(old, 2500)]
    payment = capture(BIZUM_RECEIVED).json()["movement_id"]
    before = movement(api, payment)
    assert before["splits"] == [refund(2500, old)]

    dinner = purchase(capture, "03/11", "40,13", "CENA EJEMPLO ES")

    after = movement(api, payment)
    assert after["status"] == "pending"
    assert after["splits"] == [refund(2500, dinner)]
    assert after["proposal"]["basis"] == "memo_merchant"
    assert after["proposal"]["alternative"] == {
        "parts": [{"amount_cents": 2500, "refund_of": old, "category": None}]
    }
    assert len(ai.refund_questions) == 2
    assert [(e.id, e.remaining_cents) for e in ai.refund_questions[-1].expenses] == [
        (old, 3014),
        (dinner, 4013),
    ]
    [change] = api.get("/api/changes").json()["changes"]
    ai.refund = [(dinner, 2500)]
    purchase(capture, "02/11", "5,00", "BAR EJEMPLO ES")
    assert movement(api, payment)["proposal"]["alternative"] is None
    latest = api.get("/api/changes").json()["changes"][0]
    assert latest != change
    assert api.post(f"/api/changes/{latest['id']}/undo").status_code == 200
    assert movement(api, payment) == after


@pytest.mark.parametrize("category", [None, "Otros"])
def test_a_hand_entry_at_the_window_boundary_reserves_room_oldest_first(
    api: TestClient, ai: FakeAI, category: str | None
) -> None:
    later = enter(api, amount_cents=700, date="2026-11-05").json()["id"]
    first = enter(api, amount_cents=800).json()["id"]
    ai.fails = True

    expense = enter(api, date="2026-11-02", category=category).json()

    assert movement(api, first)["splits"] == [refund(800, expense["id"])]
    assert movement(api, later)["splits"] == [income(700, "Otros ingresos")]
    assert expense["remaining_cents"] == 440
    assert [q.amount_cents for q in ai.refund_questions] == [700, 800, 800, 700]
    assert ai.refund_questions[-1].expenses[0].remaining_cents == 440
    [change] = api.get("/api/changes").json()["changes"]
    assert api.post(f"/api/changes/{change['id']}/undo").status_code == 200
    assert movement(api, first)["splits"] == [income(800, "Otros ingresos")]
    assert movement(api, expense["id"])["remaining_cents"] == 1240


def test_cash_rechecks_only_pending_payments_on_or_after_its_day(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    earlier = enter(api, amount_cents=600).json()
    confirmed = bizum(capture, "7,00")
    assert api.post(f"/api/movements/{confirmed}/confirm").status_code == 200
    pending = bizum(capture, "8,00", memo="-")
    ai.refund_questions.clear()
    changes = api.get("/api/changes").json()
    purchase(capture, "04/10", "20,16", "BAR EJEMPLO ES")
    assert not ai.refund_questions
    assert api.get("/api/changes").json() == changes

    expense = api.post(
        "/api/capture/cash",
        headers={"X-Api-Token": CAPTURE_TOKEN},
        json={"amount_cents": 1000},
    ).json()["movement_id"]

    assert movement(api, earlier["id"]) == earlier
    assert movement(api, confirmed)["splits"] == [income(700, "Otros ingresos")]
    assert movement(api, pending)["splits"] == [refund(800, expense)]
    assert [q.amount_cents for q in ai.refund_questions] == [800]


def test_a_payment_left_waiting_by_a_new_rule_does_not_log_the_same_decision_again(
    api: TestClient, capture: Capture
) -> None:
    payment = bizum(capture, "9,99")
    add_rule(api, TENANT, **PAYBACK)
    waiting = movement(api, payment)
    history = api.get("/api/changes").json()

    purchase(capture, "04/11", "14,05", "BAR EJEMPLO ES")

    assert movement(api, payment) == waiting
    assert api.get("/api/changes").json() == history


def test_a_waiting_rule_claims_its_expense_before_an_older_guess(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    add_rule(api, TENANT, **PAYBACK)
    earlier = bizum(capture, "9,99", "Luis Pérez M.")
    ruled = bizum(capture, "9,99")
    ai.refund_questions.clear()

    expense = purchase(capture, "05/11", "9,99", "PLATAFORMA EJEMPLO ES")

    assert movement(api, ruled)["status"] == "confirmed"
    assert movement(api, ruled)["splits"] == [refund(999, expense)]
    assert movement(api, earlier)["status"] == "pending"
    assert movement(api, earlier)["splits"] == [income(999, "Otros ingresos")]
    assert movement(api, expense)["remaining_cents"] == 0
    assert [q.contact for q in ai.refund_questions] == ["Luis Pérez M."]


def test_the_same_ai_decision_does_not_create_history(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    ai.refund = []
    payment = bizum(capture, "8,00")
    before = movement(api, payment)
    purchase(capture, "04/11", "12,00", "BAR EJEMPLO ES")
    assert len(ai.refund_questions) == 2
    assert movement(api, payment) == before
    assert api.get("/api/changes").json()["changes"] == []
