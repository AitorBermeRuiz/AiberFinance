"""The same merchant and amount two months running asks in the Inbox «¿Se repite cada
mes?»: «Sí» adds the recurring payment, «No» is remembered, and both can be undone."""

from typing import Any

from conftest import Capture, mark, purchase, recurring
from fastapi.testclient import TestClient

# The tests' day is 5 November 2026.
GYM = "GIMNASIO EJEMPLO ES"


def inbox(api: TestClient) -> dict[str, Any]:
    body: dict[str, Any] = api.get("/api/inbox").json()
    return body


def dismiss(api: TestClient, merchant: str = GYM) -> Any:
    return api.post("/api/repeat-suggestions/dismiss", json={"merchant": merchant})


def test_the_same_amount_in_two_consecutive_months_is_a_card_in_the_inbox(
    api: TestClient, capture: Capture
) -> None:
    purchase(capture, "05/09", GYM, "8,49")
    assert inbox(api)["repeat_suggestions"] == []
    purchase(capture, "05/10", GYM, "8,49")

    body = inbox(api)
    (card,) = body["repeat_suggestions"]
    assert card | {"movement_id": 0} == {
        "merchant": GYM,
        "amount_cents": 849,
        "movement_id": 0,
    }
    assert body["count"] == len(body["movements"]) + 1


def test_another_amount_or_a_month_in_between_asks_nothing(
    api: TestClient, capture: Capture
) -> None:
    purchase(capture, "05/09", GYM, "8,49")
    purchase(capture, "05/10", GYM, "11,36")
    purchase(capture, "05/07", "TALLER EJEMPLO ES", "21,35")
    purchase(capture, "05/09", "TALLER EJEMPLO ES", "21,35")

    assert inbox(api)["repeat_suggestions"] == []


def test_no_closes_the_card_for_good_and_undo_brings_it_back(
    api: TestClient, capture: Capture
) -> None:
    purchase(capture, "05/09", GYM, "8,49")
    purchase(capture, "05/10", GYM, "8,49")

    answer = dismiss(api)

    assert answer.status_code == 200, answer.text
    assert {"change_id", "summary"} <= answer.json().keys()
    assert inbox(api)["repeat_suggestions"] == []
    purchase(capture, "05/11", GYM, "8,49")
    assert inbox(api)["repeat_suggestions"] == []
    assert (
        api.post(f"/api/changes/{answer.json()['change_id']}/undo").status_code == 200
    )
    assert len(inbox(api)["repeat_suggestions"]) == 1


def test_no_needs_a_suggestion(api: TestClient) -> None:
    assert dismiss(api).status_code == 409


def test_si_adds_the_monthly_payment_and_the_card_goes(
    api: TestClient, capture: Capture
) -> None:
    purchase(capture, "05/09", GYM, "8,49")
    purchase(capture, "05/10", GYM, "8,49")
    (card,) = inbox(api)["repeat_suggestions"]

    change = mark(api, card["movement_id"])

    assert {"change_id", "summary"} <= change.keys()
    assert inbox(api)["repeat_suggestions"] == []
    (payment,) = recurring(api, "2026-11")["payments"]
    assert (payment["frequency"], payment["amount_cents"]) == ("monthly", 849)


def test_after_ya_no_lo_pago_it_comes_back_at_the_second_charge(
    api: TestClient, capture: Capture
) -> None:
    mark(api, purchase(capture, "05/07", GYM, "8,49"))
    purchase(capture, "05/08", GYM, "8,49")
    (payment,) = recurring(api, "2026-08")["payments"]
    api.post(f"/api/recurring/{payment['id']}/stop", json={"month": "2026-09"})

    purchase(capture, "05/09", GYM, "8,49")
    assert inbox(api)["repeat_suggestions"] == []
    purchase(capture, "05/10", GYM, "8,49")
    assert len(inbox(api)["repeat_suggestions"]) == 1


def test_a_pair_of_months_long_gone_asks_nothing(
    api: TestClient, capture: Capture
) -> None:
    purchase(capture, "05/06", GYM, "8,49")
    purchase(capture, "05/07", GYM, "8,49")

    assert inbox(api)["repeat_suggestions"] == []


def test_no_says_it_silences_the_merchant_for_every_amount(
    api: TestClient, capture: Capture
) -> None:
    purchase(capture, "05/09", GYM, "8,49")
    purchase(capture, "05/10", GYM, "8,49")

    summary = dismiss(api).json()["summary"]

    assert GYM in summary
    assert "8,49" not in summary
    assert "ningún importe" in summary


def test_a_recurring_payment_of_another_amount_does_not_hide_the_card(
    api: TestClient, capture: Capture
) -> None:
    api.post(
        "/api/rules",
        json={"match_text": "AMAZON", "category": "Otros", "amount_cents": 499},
    )
    mark(api, purchase(capture, "05/08", "AMAZON ES", "4,99"))

    purchase(capture, "05/09", "AMAZON MARKETPLACE ES", "21,35")
    purchase(capture, "05/10", "AMAZON MARKETPLACE ES", "21,35")

    (card,) = inbox(api)["repeat_suggestions"]
    assert card["amount_cents"] == 2135


def test_si_for_a_stopped_payment_restarts_it_from_the_latest_charge_and_undo_stops_it(
    api: TestClient, capture: Capture
) -> None:
    mark(api, purchase(capture, "05/07", GYM, "8,49"))
    purchase(capture, "05/08", GYM, "8,49")
    (payment,) = recurring(api, "2026-08")["payments"]
    api.post(f"/api/recurring/{payment['id']}/stop", json={"month": "2026-09"})
    purchase(capture, "05/09", GYM, "8,49")
    latest = purchase(capture, "05/10", GYM, "8,49")
    (card,) = inbox(api)["repeat_suggestions"]
    assert card["movement_id"] == latest

    change = mark(api, card["movement_id"])

    assert inbox(api)["repeat_suggestions"] == []
    assert recurring(api, "2026-09")["payments"] == []  # from the latest charge on
    (running,) = recurring(api, "2026-11")["payments"]
    assert running["id"] == payment["id"]
    assert api.post(f"/api/changes/{change['change_id']}/undo").status_code == 200
    assert recurring(api, "2026-11")["payments"] == []
    assert len(inbox(api)["repeat_suggestions"]) == 1
