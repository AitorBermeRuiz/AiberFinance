from collections.abc import Callable

import httpx2
from conftest import BIZUM_NO_MEMO, BIZUM_RECEIVED, CARD_PURCHASE, FakeAI
from fastapi.testclient import TestClient
from test_proposing_an_incoming_payment import purchase
from test_proposing_an_incoming_payment_by_a_rule import income, movement

Capture = Callable[..., httpx2.Response]
SUMMARY = "Confirmado SUPERMERCADO EJEMPLO ES 12,40 € del 03/11 en Otros."


def test_undoing_a_confirm_returns_the_movement_to_the_inbox(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    change_id = api.post(f"/api/movements/{movement_id}/confirm").json()["change_id"]

    answer = api.post(f"/api/changes/{change_id}/undo")

    assert answer.status_code == 200
    assert answer.json()["change_id"] not in (None, change_id)
    assert answer.json()["summary"] == f"Deshecho: {SUMMARY}"
    inbox = api.get("/api/inbox").json()
    assert [m["id"] for m in inbox["movements"]] == [movement_id]
    assert inbox["movements"][0]["splits"] == [
        {
            "amount_cents": 1240,
            "kind": "expense",
            "category": "Otros",
            "refund_of": None,
        }
    ]


def test_undoing_a_change_twice_is_refused_with_a_spanish_sentence(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    change_id = api.post(f"/api/movements/{movement_id}/confirm").json()["change_id"]
    api.post(f"/api/changes/{change_id}/undo")

    answer = api.post(f"/api/changes/{change_id}/undo")

    assert answer.status_code == 409
    assert answer.json() == {"detail": "Ese cambio ya está deshecho."}


def test_undo_is_refused_when_the_movement_was_changed_afterwards(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    first = api.post(f"/api/movements/{movement_id}/confirm").json()["change_id"]
    undo = api.post(f"/api/changes/{first}/undo").json()["change_id"]
    api.post(f"/api/movements/{movement_id}/confirm")  # confirmed again, after the undo

    answer = api.post(f"/api/changes/{undo}/undo")

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": (
            "No se puede deshacer: el movimiento ha cambiado después de ese cambio."
        )
    }
    assert api.get("/api/inbox").json()["count"] == 0  # the newer confirm is kept


def test_an_undo_cannot_be_undone(api: TestClient, capture: Capture) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    confirm = api.post(f"/api/movements/{movement_id}/confirm").json()["change_id"]
    undo = api.post(f"/api/changes/{confirm}/undo").json()["change_id"]

    answer = api.post(f"/api/changes/{undo}/undo")

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "Un «Deshecho» no se puede deshacer: vuelve a hacer el cambio."
    }
    assert api.get("/api/inbox").json()["count"] == 1  # still pending


def test_a_later_change_to_another_movement_does_not_block_undo(
    api: TestClient, capture: Capture
) -> None:
    first = capture(CARD_PURCHASE).json()["movement_id"]
    second = capture(CARD_PURCHASE.replace("12,40", "5,00")).json()["movement_id"]
    change_id = api.post(f"/api/movements/{first}/confirm").json()["change_id"]
    api.post(f"/api/movements/{second}/confirm")

    answer = api.post(f"/api/changes/{change_id}/undo")

    assert answer.status_code == 200
    assert [m["id"] for m in api.get("/api/inbox").json()["movements"]] == [first]


def test_undoing_a_change_that_does_not_exist_is_refused(api: TestClient) -> None:
    answer = api.post("/api/changes/999/undo")

    assert answer.status_code == 404
    assert answer.json() == {"detail": "Ese cambio no existe."}


def test_the_recent_changes_come_newest_first_saying_which_were_undone(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    confirm = api.post(f"/api/movements/{movement_id}/confirm").json()["change_id"]
    undo = api.post(f"/api/changes/{confirm}/undo").json()["change_id"]

    answer = api.get("/api/changes")

    assert answer.status_code == 200
    assert answer.json() == {
        "changes": [
            {
                "id": undo,
                "changed_at": "2026-11-05 13:01",
                "summary": f"Deshecho: {SUMMARY}",
                "undone": False,
                "is_undo": True,
            },
            {
                "id": confirm,
                "changed_at": "2026-11-05 13:01",
                "summary": SUMMARY,
                "undone": True,
                "is_undo": False,
            },
        ]
    }


REFUND_GONE = (
    "No se puede deshacer: el gasto de ese reembolso ya no existe o ya no tiene "
    "sitio para él."
)


def test_undoing_a_delete_does_not_append_an_old_ai_alternative_to_a_new_one(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    bar = purchase(capture, "01/11", "40,13", "BAR EJEMPLO ES")
    purchase(capture, "02/11", "30,14", "CENA EJEMPLO ES")
    ai.refund = [(bar, 2500)]
    payment = capture(BIZUM_RECEIVED).json()["movement_id"]
    deletion = api.delete(f"/api/movements/{bar}").json()["change_id"]
    ai.refund = []
    purchase(capture, "03/11", "40,16", "OTRO EJEMPLO ES")
    latest = movement(api, payment)
    assert latest["proposal"]["alternative"]["parts"] == [
        {"amount_cents": 2500, "refund_of": None, "category": "Otros ingresos"}
    ]

    assert api.post(f"/api/changes/{deletion}/undo").status_code == 200
    assert movement(api, payment) == latest


def test_undoing_an_expense_correction_does_not_replace_a_new_ai_income_reason(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    bar = purchase(capture, "02/11", "40,13", "BAR EJEMPLO ES")
    payment = capture(BIZUM_NO_MEMO).json()["movement_id"]
    assert movement(api, payment)["proposal"]["basis"] == "search"
    correction = api.put(
        f"/api/movements/{bar}/splits", json={"category": "Alimentación"}
    ).json()["change_id"]
    ai.refund = []
    purchase(capture, "03/11", "40,16", "OTRO EJEMPLO ES")
    latest = movement(api, payment)
    assert latest["splits"] == [income(2500, "Otros ingresos")]
    assert latest["proposal"]["basis"] == "ai"

    assert api.post(f"/api/changes/{correction}/undo").status_code == 200
    assert movement(api, payment) == latest


def test_undo_never_points_a_refund_at_an_expense_deleted_afterwards(
    api: TestClient, capture: Capture
) -> None:
    dinner = capture(CARD_PURCHASE.replace("12,40", "40,10")).json()["movement_id"]
    payment = capture(BIZUM_NO_MEMO).json()["movement_id"]
    corrected = api.put(
        f"/api/movements/{payment}/splits", json={"category": "Otros ingresos"}
    ).json()["change_id"]
    api.delete(f"/api/movements/{dinner}")  # no refund points at it now

    answer = api.post(f"/api/changes/{corrected}/undo")

    assert answer.status_code == 409
    assert answer.json() == {"detail": REFUND_GONE}
    movement = api.get(f"/api/movements/{payment}").json()
    assert movement["splits"][0]["kind"] == "income"  # nothing half restored


def test_undoing_the_delete_of_a_refund_whose_expense_is_gone_is_refused(
    api: TestClient, capture: Capture
) -> None:
    dinner = capture(CARD_PURCHASE.replace("12,40", "40,10")).json()["movement_id"]
    payment = capture(BIZUM_NO_MEMO).json()["movement_id"]
    deleted = api.delete(f"/api/movements/{payment}").json()["change_id"]
    api.delete(f"/api/movements/{dinner}")

    answer = api.post(f"/api/changes/{deleted}/undo")

    assert answer.status_code == 409
    assert answer.json() == {"detail": REFUND_GONE}
    assert api.get(f"/api/movements/{payment}").status_code == 404


def test_undo_never_refunds_an_expense_beyond_its_amount(
    api: TestClient, capture: Capture
) -> None:
    dinner = capture(CARD_PURCHASE.replace("12,40", "40,10")).json()["movement_id"]
    first = capture(BIZUM_NO_MEMO).json()["movement_id"]
    corrected = api.put(
        f"/api/movements/{first}/splits", json={"category": "Otros ingresos"}
    ).json()["change_id"]
    # From someone else, so memory does not take it: the dinner's refund, 15 € left.
    capture(BIZUM_NO_MEMO.replace("Ana López G.", "Luis Pérez M."))

    answer = api.post(f"/api/changes/{corrected}/undo")

    assert answer.status_code == 409
    assert answer.json() == {"detail": REFUND_GONE}
    assert api.get(f"/api/movements/{dinner}").json()["remaining_cents"] == 1510


def test_a_deleted_payment_once_proposed_for_an_expense_does_not_block_its_undo(
    api: TestClient, capture: Capture
) -> None:
    dinner = capture(CARD_PURCHASE.replace("12,40", "40,10")).json()["movement_id"]
    payment = capture(BIZUM_RECEIVED).json()["movement_id"]
    api.put(f"/api/movements/{payment}/splits", json={"category": "Otros ingresos"})
    corrected = api.put(
        f"/api/movements/{dinner}/splits", json={"category": "Ocio"}
    ).json()["change_id"]
    api.delete(f"/api/movements/{payment}")

    answer = api.post(f"/api/changes/{corrected}/undo")

    assert answer.status_code == 200
    assert (
        api.get(f"/api/movements/{dinner}").json()["splits"][0]["category"] == "Otros"
    )


def test_undoing_the_delete_of_an_income_once_proposed_as_a_refund_of_a_deleted_expense(
    api: TestClient, capture: Capture
) -> None:
    dinner = capture(CARD_PURCHASE.replace("12,40", "40,10")).json()["movement_id"]
    payment = capture(BIZUM_RECEIVED).json()["movement_id"]
    api.put(f"/api/movements/{payment}/splits", json={"category": "Otros ingresos"})
    deleted = api.delete(f"/api/movements/{payment}").json()["change_id"]
    api.delete(f"/api/movements/{dinner}")

    answer = api.post(f"/api/changes/{deleted}/undo")

    assert answer.status_code == 200
    assert api.get(f"/api/movements/{payment}").json()["splits"][0]["kind"] == "income"
