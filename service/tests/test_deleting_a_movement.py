from collections.abc import Callable

import httpx2
from conftest import BIZUM_NO_MEMO, BIZUM_RECEIVED, CAPTURE_TOKEN, CARD_PURCHASE, FakeAI
from fastapi.testclient import TestClient
from test_entering_a_movement_by_hand import enter
from test_managing_expense_rules import add_rule
from test_proposing_an_incoming_payment import expect_back, purchase
from test_proposing_an_incoming_payment_by_a_rule import (
    PAYBACK,
    TENANT,
    bizum,
    income,
    movement,
    refund,
)

Capture = Callable[..., httpx2.Response]
SUMMARY = "Borrado SUPERMERCADO EJEMPLO ES 12,40 € del 03/11 en Otros."


def test_a_deleted_movement_is_gone_and_stops_counting(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    answer = api.delete(f"/api/movements/{movement_id}")

    assert answer.status_code == 200
    assert answer.json()["summary"] == SUMMARY
    assert api.get(f"/api/movements/{movement_id}").status_code == 404
    assert api.get("/api/inbox").json()["count"] == 0
    spent = api.get("/api/budget", params={"month": "2026-11"}).json()["categories"]
    assert ("Otros", 0) in [(c["category"], c["spent_cents"]) for c in spent]
    assert api.get("/api/changes").json()["changes"][0]["summary"] == SUMMARY


def test_undoing_a_delete_puts_the_movement_back_as_it_was(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    before = api.get(f"/api/movements/{movement_id}").json()
    change_id = api.delete(f"/api/movements/{movement_id}").json()["change_id"]

    answer = api.post(f"/api/changes/{change_id}/undo")

    assert answer.status_code == 200
    assert answer.json()["summary"] == f"Deshecho: {SUMMARY}"
    assert api.get(f"/api/movements/{movement_id}").json() == before
    assert before["proposal"] is not None  # the proposal's reason comes back too


def test_undoing_a_delete_leaves_a_movement_captured_afterwards(
    api: TestClient, capture: Capture
) -> None:
    deleted = capture(CARD_PURCHASE).json()["movement_id"]
    change_id = api.delete(f"/api/movements/{deleted}").json()["change_id"]
    later = capture(CARD_PURCHASE.replace("12,40", "5,00")).json()["movement_id"]

    api.post(f"/api/changes/{change_id}/undo")

    inbox = api.get("/api/inbox").json()["movements"]
    assert later != deleted  # a deleted id is never handed out again
    assert sorted((m["id"], m["amount_cents"]) for m in inbox) == [
        (deleted, -1240),
        (later, -500),
    ]


def test_a_change_before_the_delete_cannot_be_undone_after_it(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    confirm = api.post(f"/api/movements/{movement_id}/confirm").json()["change_id"]
    api.delete(f"/api/movements/{movement_id}")

    answer = api.post(f"/api/changes/{confirm}/undo")

    assert answer.status_code == 409
    assert api.get(f"/api/movements/{movement_id}").status_code == 404


def test_deleting_a_movement_that_does_not_exist_is_refused(api: TestClient) -> None:
    answer = api.delete("/api/movements/999")

    assert answer.status_code == 404
    assert answer.json() == {"detail": "Ese movimiento no existe."}


def test_deleting_a_late_expense_returns_the_payment_to_pending_income_and_undo_links_it(
    api: TestClient, ai: FakeAI
) -> None:
    payment = enter(api, account="Openbank", amount_cents=800).json()
    expense = enter(api, account="Openbank", amount_cents=-1000).json()
    linked = movement(api, payment["id"])
    assert linked["splits"] == [refund(800, expense["id"])]

    answer = api.delete(f"/api/movements/{expense['id']}")

    assert answer.status_code == 200
    assert movement(api, payment["id"]) == payment
    assert ai.refund_questions[-1].expenses == ()
    assert len(ai.refund_questions) == 3
    assert api.get(f"/api/movements/{expense['id']}").status_code == 404
    change = answer.json()["change_id"]
    assert api.post(f"/api/changes/{change}/undo").status_code == 200
    assert movement(api, payment["id"]) == linked
    assert movement(api, expense["id"]) == expense


def test_immediate_deletion_restores_the_original_destination_even_if_the_search_changed(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    bar = purchase(capture, "01/11", "40,13", "BAR EJEMPLO ES")
    pizza = purchase(capture, "02/11", "30,14", "PIZZA EJEMPLO ES")
    ai.refund = [(pizza, 2500)]
    payment = capture(BIZUM_RECEIVED).json()["movement_id"]
    expect_back(api, bar, 3012)
    assert movement(api, payment)["splits"] == [refund(2500, pizza)]
    original = api.get("/api/inbox").json()

    dinner = purchase(capture, "03/11", "30,17", "CENA EJEMPLO ES")
    assert movement(api, payment)["splits"] == [refund(2500, dinner)]
    linked = api.get("/api/inbox").json()
    answer = api.delete(f"/api/movements/{dinner}")

    assert answer.status_code == 200
    assert api.get("/api/inbox").json() == original
    assert len(ai.refund_questions) == 3
    change = answer.json()["change_id"]
    assert api.post(f"/api/changes/{change}/undo").status_code == 200
    assert api.get("/api/inbox").json() == linked


def test_immediate_deletion_reverses_an_indirect_change_to_another_refund(
    api: TestClient, capture: Capture
) -> None:
    cash = api.post(
        "/api/capture/cash",
        headers={"X-Api-Token": CAPTURE_TOKEN},
        json={"amount_cents": 274},
    ).json()["movement_id"]
    payment = bizum(capture, "1,37", memo="-")
    original = movement(api, payment)
    assert original["proposal"]["basis"] == "search"
    marked = api.put(f"/api/movements/{cash}/expected-refund", json={"fraction": "1/2"})
    assert marked.status_code == 200
    card = purchase(capture, "03/11", "1,37", "BAR EJEMPLO ES")
    changed = movement(api, payment)
    assert changed["proposal"]["basis"] == "expected_exact"

    answer = api.delete(f"/api/movements/{card}")

    assert answer.status_code == 200
    assert movement(api, payment) == original
    change = answer.json()["change_id"]
    assert api.post(f"/api/changes/{change}/undo").status_code == 200
    assert movement(api, payment) == changed


def test_deleting_rechecks_confirmed_mixed_and_pending_refunds_in_one_change(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    other = purchase(capture, "02/11", "14,05", "BAR EJEMPLO ES")
    dinner = purchase(capture, "03/11", "25,45", "CENA EJEMPLO ES")
    first = bizum(capture, "12,45", memo="-")
    second = bizum(capture, "9,50", memo="-")
    parts = [
        {"refund_of": dinner, "amount_cents": 700},
        {"refund_of": other, "amount_cents": 345},
        {"category": "Otros ingresos", "amount_cents": 200},
    ]
    chosen = api.put(
        f"/api/movements/{first}/splits", json={"parts": parts, "note": "Cena"}
    )
    assert chosen.status_code == 200
    ids = [other, dinner, first, second]
    before = [movement(api, i) for i in ids]
    ai.refund_questions.clear()

    answer = api.delete(f"/api/movements/{dinner}")

    assert answer.status_code == 200
    assert [q.amount_cents for q in ai.refund_questions] == [1245, 950]
    assert movement(api, first)["status"] == "pending"
    assert movement(api, first)["splits"] == [refund(1245, other)]
    assert movement(api, second)["splits"] == [income(950, "Otros ingresos")]
    assert movement(api, second)["status"] == "pending"
    assert movement(api, other)["remaining_cents"] == 160
    change = answer.json()["change_id"]
    deletion, correction = api.get("/api/changes").json()["changes"]
    assert deletion["id"] == change
    assert correction["id"] < change
    assert api.post(f"/api/changes/{change}/undo").status_code == 200
    assert [movement(api, i) for i in ids] == before


def test_a_replacement_selected_by_rule_still_needs_confirmation_after_deletion(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    add_rule(api, TENANT, **PAYBACK)
    other = purchase(capture, "01/11", "9,99", "PLATAFORMA EJEMPLO ES")
    latest = purchase(capture, "02/11", "9,99", "PLATAFORMA EJEMPLO ES")
    payment = bizum(capture, "9,99")
    assert movement(api, payment)["status"] == "confirmed"

    answer = api.delete(f"/api/movements/{latest}")

    assert answer.status_code == 200
    assert movement(api, payment)["splits"] == [refund(999, other)]
    assert movement(api, payment)["status"] == "pending"
    assert not ai.refund_questions
    replacement = movement(api, payment)
    history = api.get("/api/changes").json()
    purchase(capture, "04/11", "14,05", "BAR EJEMPLO ES")
    assert movement(api, payment) == replacement
    assert api.get("/api/changes").json() == history
    assert api.post(f"/api/movements/{payment}/confirm").status_code == 200
    change = answer.json()["change_id"]
    refused = api.post(f"/api/changes/{change}/undo")
    assert refused.status_code == 409
    assert refused.json() == {
        "detail": "No se puede deshacer: el movimiento ha cambiado después de ese cambio."
    }
    assert api.get(f"/api/movements/{latest}").status_code == 404
    assert movement(api, payment)["status"] == "confirmed"


def test_deleting_a_transfer_side_deletes_its_created_side_and_undo_brings_both_back(
    api: TestClient, capture: Capture
) -> None:
    expense = purchase(capture, "03/11", "37,41", "TIENDA EJEMPLO ES")
    api.put(f"/api/movements/{expense}/transfer", json={"account": "Efectivo"})
    captured = movement(api, expense)
    created = movement(api, captured["transfer"]["pair_id"])

    answer = api.delete(f"/api/movements/{expense}")

    assert answer.status_code == 200
    assert answer.json()["summary"] == (
        "Borrado TIENDA EJEMPLO ES 37,41 € del 03/11 en Traspaso con Efectivo."
    )
    assert api.get(f"/api/movements/{expense}").status_code == 404
    assert api.get(f"/api/movements/{created['id']}").status_code == 404
    undone = api.post(f"/api/changes/{answer.json()['change_id']}/undo")
    assert undone.status_code == 200
    assert movement(api, expense) == captured
    assert movement(api, created["id"]) == created


def test_deleting_the_created_side_of_a_transfer_is_refused(
    api: TestClient, capture: Capture
) -> None:
    expense = purchase(capture, "03/11", "37,41", "TIENDA EJEMPLO ES")
    api.put(f"/api/movements/{expense}/transfer", json={"account": "Efectivo"})
    created = movement(api, expense)["transfer"]["pair_id"]

    answer = api.delete(f"/api/movements/{created}")

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "Ese lado del traspaso lo creó la app: se borra con su pareja."
    }
    assert movement(api, created)["transfer"]["pair_id"] == expense


def test_undoing_a_delete_gives_back_the_expense_a_refund_was_proposed_for(
    api: TestClient, capture: Capture
) -> None:
    dinner = capture(CARD_PURCHASE.replace("12,40", "40,10")).json()["movement_id"]
    payment = capture(BIZUM_NO_MEMO).json()["movement_id"]
    api.put(f"/api/movements/{payment}/splits", json={"category": "Otros ingresos"})
    proposed = api.get(f"/api/movements/{payment}").json()["proposal"]
    change_id = api.delete(f"/api/movements/{dinner}").json()["change_id"]
    assert api.get(f"/api/movements/{payment}").json()["proposal"] == {
        "basis": "search",
        "reason": "Se propuso como reembolso de un gasto que ya no existe.",
        "alternative": None,
    }

    api.post(f"/api/changes/{change_id}/undo")

    assert api.get(f"/api/movements/{payment}").json()["proposal"] == proposed
