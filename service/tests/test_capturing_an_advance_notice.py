"""The advance notice of a direct debit is stored without creating a movement. Made-up
notices in Openbank's real shape; the card settlement's is ignored with the other notices
that are no movement, in test_capturing_a_notice.py."""

import sqlite3
from pathlib import Path

from conftest import CAPTURE_TOKEN, Clock
from fastapi.testclient import TestClient

DIRECT_DEBIT = (
    "Te informamos de que recibirás un cargo por importe de 54,90 EUR de RENTING "
    "EJEMPLO S.A. en tu cuenta acabada en  ***7351 el día 2026-11-16. +info: 900 000 "
    "000 o 910 000 000"
)


def capture(api: TestClient, raw_text: str) -> dict[str, object]:
    answer = api.post(
        "/api/capture/notices",
        json={
            "source": "openbank",
            "raw_text": raw_text,
            "received_at": "2026-11-10T09:15:30+01:00",
        },
        headers={"X-Api-Token": CAPTURE_TOKEN},
    )
    body: dict[str, object] = answer.json()
    return body


def everything_stored(store_path: Path) -> str:
    with sqlite3.connect(store_path) as connection:
        return "\n".join(connection.iterdump())


def test_a_direct_debit_advance_notice_is_stored_and_creates_no_movement(
    api: TestClient, store_path: Path
) -> None:
    answer = capture(api, DIRECT_DEBIT)

    assert answer == {"status": "advance_notice", "movement_id": None}
    assert api.get("/api/inbox").json() == {"count": 0, "movements": []}
    with sqlite3.connect(store_path) as connection:
        stored = connection.execute(
            "SELECT account.name, issuer, amount_cents, due_date, received_at, "
            "ignored_at FROM advance_notice JOIN account ON account.id = account_id"
        ).fetchall()
    assert stored == [
        (
            "Openbank",
            "RENTING EJEMPLO S.A.",
            -5490,
            "2026-11-16",
            "2026-11-10 09:15",
            None,
        )
    ]
    assert "7351" not in everything_stored(store_path)


def test_the_same_advance_notice_within_a_minute_is_a_duplicate(
    api: TestClient, clock: Clock
) -> None:
    capture(api, DIRECT_DEBIT)
    clock.wait(30)

    assert capture(api, DIRECT_DEBIT)["status"] == "duplicate"
