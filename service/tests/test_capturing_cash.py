import pytest
from conftest import CAPTURE_TOKEN
from fastapi.testclient import TestClient


def test_a_cash_expense_from_the_shortcut_waits_in_the_inbox_in_efectivo(
    api: TestClient,
) -> None:
    answer = api.post(
        "/api/capture/cash",
        json={"amount_cents": 350, "memo": "Café"},
        headers={"X-Api-Token": CAPTURE_TOKEN},
    )

    assert answer.status_code == 200
    assert answer.json() == {
        "status": "created",
        "movement_id": answer.json()["movement_id"],
    }
    inbox = api.get("/api/inbox").json()
    assert inbox["count"] == 1
    movement = inbox["movements"][0]
    assert movement["id"] == answer.json()["movement_id"]
    assert (movement["account"], movement["date"], movement["time"]) == (
        "Efectivo",
        "2026-11-05",  # now, on the service's clock
        "13:00",
    )
    assert (movement["amount_cents"], movement["memo"], movement["status"]) == (
        -350,
        "Café",
        "pending",
    )
    assert movement["splits"] == [
        {"amount_cents": 350, "kind": "expense", "category": "Otros", "refund_of": None}
    ]


@pytest.mark.parametrize("headers", [{}, {"X-Api-Token": "wrong-token"}])
def test_a_cash_expense_without_the_right_token_is_refused_and_stores_nothing(
    api: TestClient, headers: dict[str, str]
) -> None:
    answer = api.post(
        "/api/capture/cash", json={"amount_cents": 350, "memo": "Café"}, headers=headers
    )

    assert answer.status_code == 401
    assert answer.json() == {"detail": "Falta el token de captura o no es el correcto."}
    assert api.get("/api/inbox").json() == {"count": 0, "movements": [], "same_as": []}


def test_a_caller_without_the_token_learns_nothing_from_a_cash_body_that_is_not_json(
    api: TestClient,
) -> None:
    answer = api.post(
        "/api/capture/cash",
        content="{not json",
        headers={"Content-Type": "application/json"},
    )

    assert answer.status_code == 401


@pytest.mark.parametrize(
    "body",
    [
        {"amount_cents": 0, "memo": "Café"},
        {"amount_cents": -350, "memo": "Café"},
        {"amount_cents": 350, "memo": "Café", "date": "2026-11-01"},
    ],
)
def test_a_cash_expense_that_does_not_fit_is_refused(
    api: TestClient, body: dict[str, object]
) -> None:
    answer = api.post(
        "/api/capture/cash", json=body, headers={"X-Api-Token": CAPTURE_TOKEN}
    )

    assert answer.status_code == 422
    assert api.get("/api/inbox").json()["count"] == 0
