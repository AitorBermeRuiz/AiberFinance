"""An advance notice that matches no recurring payment asks in the Inbox whether it
repeats; the owner adds the payment or ignores the notice, and either can be undone."""

from datetime import timedelta
from typing import Any

from conftest import CAPTURE_TOKEN, NOW, Clock
from fastapi.testclient import TestClient

# The tests' day is 5 November 2026.
DEBIT = (
    "Te informamos de que recibirás un cargo por importe de 322,09 EUR de RENTING "
    "EJEMPLO S.A. en tu cuenta acabada en  ***0000 el día 2026-11-16. +info: 900 000 "
    "000 o 910 000 000"
)
SETTLEMENT = (
    "Info: Se cargarán 260,00EUR por liquidación tarjeta crédito. Ten el importe "
    "disponible en cuenta *0000 el ultimo día hábil de mes y evita impagos."
)


def announce(api: TestClient, raw_text: str = DEBIT) -> str:
    answer = api.post(
        "/api/capture/notices",
        json={
            "source": "openbank",
            "raw_text": raw_text,
            "received_at": "2026-11-04T09:15:30+01:00",
        },
        headers={"X-Api-Token": CAPTURE_TOKEN},
    )
    status: str = answer.json()["status"]
    return status


def inbox(api: TestClient) -> dict[str, Any]:
    body: dict[str, Any] = api.get("/api/inbox").json()
    return body


def recurring(api: TestClient, month: str = "2026-11") -> list[dict[str, Any]]:
    payments: list[dict[str, Any]] = api.get(
        "/api/recurring", params={"month": month}
    ).json()["payments"]
    return payments


def test_an_advance_notice_with_no_matching_payment_is_a_card_in_the_inbox(
    api: TestClient,
) -> None:
    assert announce(api) == "advance_notice"

    body = inbox(api)
    (card,) = body["advance_notices"]
    assert card | {"id": 0} == {
        "id": 0,
        "bank": "Openbank",
        "issuer": "RENTING EJEMPLO S.A.",
        "amount_cents": 32209,
        "due_date": "2026-11-16",
    }
    assert body["count"] == 1
    assert body["movements"] == []


def test_accepting_adds_the_recurring_payment_expected_that_month_as_announced(
    api: TestClient,
) -> None:
    (card,) = (announce(api), inbox(api)["advance_notices"])[1]

    answer = api.post(
        f"/api/advance-notices/{card['id']}/accept",
        json={"category": "Otros", "frequency": "monthly"},
    )

    assert answer.status_code == 200, answer.text
    assert {"change_id", "summary"} <= answer.json().keys()
    assert inbox(api)["advance_notices"] == []
    assert inbox(api)["count"] == 0
    (payment,) = recurring(api)
    assert (
        payment["display_name"],
        payment["day"],
        payment["amount_cents"],
        payment["status"],
        payment["announced"],
        payment["account"],
        payment["category"],
    ) == ("RENTING EJEMPLO S.A.", 16, 32209, "expected", True, "Openbank", "Otros")
    assert recurring(api, "2026-12")[0]["day"] == 16  # and the next month


def test_accepting_every_year_expects_it_in_the_month_it_is_due(
    api: TestClient,
) -> None:
    announce(api)
    (card,) = inbox(api)["advance_notices"]

    api.post(
        f"/api/advance-notices/{card['id']}/accept",
        json={"category": "Otros", "frequency": "yearly"},
    )

    yearly = api.get("/api/recurring", params={"month": "2026-11"}).json()["yearly"]
    assert [(p["month"], p["day"], p["amount_cents"]) for p in yearly] == [
        (11, 16, 32209)
    ]


def test_accepting_marks_the_rule_the_notice_text_already_has_and_keeps_its_category(
    api: TestClient,
) -> None:
    api.post(
        "/api/rules",
        json={
            "kind": "expense",
            "match_text": "RENTING EJEMPLO S.A.",
            "category": "Ocio",
        },
    )
    announce(api)
    (card,) = inbox(api)["advance_notices"]

    answer = api.post(
        f"/api/advance-notices/{card['id']}/accept",
        json={"category": "Otros", "frequency": "monthly"},
    )

    assert answer.status_code == 200, answer.text
    (payment,) = recurring(api)
    assert (payment["category"], payment["day"], payment["announced"]) == (
        "Ocio",
        16,
        True,
    )


def test_accepting_is_undone_and_the_card_comes_back(api: TestClient) -> None:
    announce(api)
    (card,) = inbox(api)["advance_notices"]
    change_id = api.post(
        f"/api/advance-notices/{card['id']}/accept",
        json={"category": "Otros", "frequency": "monthly"},
    ).json()["change_id"]

    assert api.post(f"/api/changes/{change_id}/undo").status_code == 200

    assert recurring(api) == []
    assert len(inbox(api)["advance_notices"]) == 1


def test_ignoring_closes_the_card_and_changes_no_figure(api: TestClient) -> None:
    announce(api)
    (card,) = inbox(api)["advance_notices"]
    before = api.get("/api/summary").json()

    answer = api.post(f"/api/advance-notices/{card['id']}/ignore")

    assert answer.status_code == 200, answer.text
    assert {"change_id", "summary"} <= answer.json().keys()
    assert inbox(api)["advance_notices"] == []
    assert inbox(api)["count"] == 0
    assert api.get("/api/summary").json() == before


def test_ignoring_is_undone_and_the_card_comes_back(api: TestClient) -> None:
    announce(api)
    (card,) = inbox(api)["advance_notices"]
    change_id = api.post(f"/api/advance-notices/{card['id']}/ignore").json()[
        "change_id"
    ]

    assert api.post(f"/api/changes/{change_id}/undo").status_code == 200

    assert [c["id"] for c in inbox(api)["advance_notices"]] == [card["id"]]


def test_an_ignored_notice_sets_nothing_on_a_payment_added_later(
    api: TestClient,
) -> None:
    announce(api)
    (card,) = inbox(api)["advance_notices"]
    api.post(f"/api/advance-notices/{card['id']}/ignore")

    api.post(
        "/api/recurring",
        json={
            "match_text": "RENTING EJEMPLO",
            "amount_cents": 31826,
            "frequency": "monthly",
            "day": 14,
            "category": "Otros",
            "account": "Openbank",
        },
    )

    (payment,) = recurring(api)
    assert (payment["announced"], payment["day"], payment["amount_cents"]) == (
        False,
        14,
        31826,
    )


def test_a_notice_cannot_be_answered_twice_or_when_it_does_not_exist(
    api: TestClient,
) -> None:
    announce(api)
    (card,) = inbox(api)["advance_notices"]
    api.post(f"/api/advance-notices/{card['id']}/ignore")

    assert api.post(f"/api/advance-notices/{card['id']}/ignore").status_code == 409
    accepted = api.post(
        f"/api/advance-notices/{card['id']}/accept",
        json={"category": "Otros", "frequency": "monthly"},
    )
    assert accepted.status_code == 409
    assert api.post("/api/advance-notices/999/ignore").status_code == 404


def test_the_card_settlements_advance_notice_adds_no_card(api: TestClient) -> None:
    assert announce(api, SETTLEMENT) == "ignored"

    assert inbox(api)["advance_notices"] == []
    assert inbox(api)["count"] == 0


def test_the_card_leaves_the_inbox_five_days_after_the_announced_day(
    api: TestClient, clock: Clock
) -> None:
    announce(api)

    clock.now = NOW + timedelta(days=15)  # the 20th: announced for the 16th
    (card,) = inbox(api)["advance_notices"]
    assert inbox(api)["count"] == 1

    clock.now = NOW + timedelta(days=16)
    assert inbox(api)["advance_notices"] == []
    assert inbox(api)["count"] == 0
    # A card left open on a screen no longer answers.
    assert api.post(f"/api/advance-notices/{card['id']}/ignore").status_code == 409


def test_a_notice_that_no_longer_asks_still_announces_a_payment_added_later(
    api: TestClient, clock: Clock
) -> None:
    announce(api)
    clock.now = NOW + timedelta(days=16)
    assert inbox(api)["advance_notices"] == []

    api.post(
        "/api/recurring",
        json={
            "match_text": "RENTING EJEMPLO",
            "amount_cents": 31826,
            "frequency": "monthly",
            "day": 14,
            "category": "Otros",
            "account": "Openbank",
        },
    )

    (payment,) = recurring(api)
    assert (payment["announced"], payment["day"], payment["amount_cents"]) == (
        True,
        16,
        32209,
    )
