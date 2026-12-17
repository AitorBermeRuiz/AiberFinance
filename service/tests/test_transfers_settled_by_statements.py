"""Statements settle transfers: a transfer is confirmed once both its sides have their
line, and a line that names the owner is a transfer with the other bank, or else with
Inversiones, never an expense (ADR 0003). The owner's name is configuration."""

from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path
from typing import Any

import httpx2
import pytest
from caixabank_files import caixabank_account_file
from conftest import (
    TRANSFER_RECEIVED,
    Clock,
    FakeAI,
    demo_app,
    openbank_account_file,
    upload,
)
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]
OWNER = "Carla Ejemplo Pérez"


@pytest.fixture
def api(store_path: Path, ai: FakeAI, clock: Clock) -> Iterator[TestClient]:
    with TestClient(demo_app(store_path, ai, clock, owner_name=OWNER)) as client:
        yield client


def openbank(api: TestClient, *lines: tuple[str, ...]) -> dict[str, Any]:
    (file,) = upload(api, ("o.xls", openbank_account_file(*lines))).json()["files"]
    assert file["outcome"] == "imported", file
    return dict(file)


def caixabank(
    api: TestClient, *lines: tuple[date, str, str, float, float]
) -> dict[str, Any]:
    (file,) = upload(api, ("c.xls", caixabank_account_file(*lines))).json()["files"]
    assert file["outcome"] == "imported", file
    return dict(file)


def movement(api: TestClient, movement_id: int) -> dict[str, Any]:
    answer: dict[str, Any] = api.get(f"/api/movements/{movement_id}").json()
    return answer


def sent_to_myself(amount: str) -> tuple[str, ...]:
    text = f"TRANSFERENCIA INMEDIATA A FAVOR DE {OWNER} CONCEPTO ahorro"
    return ("05/11/2026", "05/11/2026", text, amount, "900,00")


def test_a_transfer_is_confirmed_once_both_sides_have_their_line_and_not_before(
    api: TestClient, capture: Capture
) -> None:
    received = capture(TRANSFER_RECEIVED.replace("260,00", "138,00")).json()[
        "movement_id"
    ]
    created = movement(api, received)["transfer"]["pair_id"]
    received_line = (
        "05/11/2026",
        "05/11/2026",
        f"TRANSFERENCIA DE {OWNER}, CONCEPTO Traspaso",
        "138,00",
        "900,00",
    )

    openbank(api, received_line)  # only one side has its line

    assert (
        movement(api, received)["status"]
        == movement(api, created)["status"]
        == "pending"
    )

    caixabank(api, (date(2026, 11, 5), "Traspaso", "Carla Openbank", -138.0, 50.0))

    assert (
        movement(api, received)["status"]
        == movement(api, created)["status"]
        == "confirmed"
    )
    assert api.get("/api/inbox").json()["count"] == 0


def test_a_line_naming_the_owner_with_no_pair_is_a_transfer_with_inversiones(
    api: TestClient,
) -> None:
    (created,) = openbank(api, sent_to_myself("-141,50"))["movements_created"]

    line = movement(api, created)
    other = movement(api, line["transfer"]["pair_id"])

    assert line["splits"] == [] and line["status"] == "pending"
    assert line["transfer"]["other_account"] == "Inversiones"
    assert (other["account"], other["amount_cents"], other["status"]) == (
        "Inversiones",
        14150,
        "pending",
    )
    assert line["proposal"]["basis"] == "own_transfer"
    assert "Inversiones" in line["proposal"]["reason"]
    assert api.get("/api/inbox").json()["count"] == 1


def test_the_same_line_with_a_matching_line_in_the_other_bank_is_a_transfer_between_the_banks(
    api: TestClient,
) -> None:
    (arrived,) = caixabank(api, (date(2026, 11, 5), "Ingreso", "Ahorro", 141.5, 50.0))[
        "movements_created"
    ]

    (created,) = openbank(api, sent_to_myself("-141,50"))["movements_created"]

    line = movement(api, created)
    assert line["transfer"]["other_account"] == "CaixaBank"
    assert line["transfer"]["pair_id"] == arrived
    assert movement(api, arrived)["splits"] == []
    assert line["status"] == movement(api, arrived)["status"] == "confirmed"
    assert api.get("/api/inbox").json()["count"] == 0


def test_undoing_the_upload_gives_the_other_banks_movement_back_as_it_was(
    api: TestClient,
) -> None:
    (arrived,) = caixabank(api, (date(2026, 11, 5), "Ingreso", "Ahorro", 141.5, 50.0))[
        "movements_created"
    ]
    before = movement(api, arrived)
    change = openbank(api, sent_to_myself("-141,50"))["change_id"]

    assert api.post(f"/api/changes/{change}/undo").status_code == 200

    assert movement(api, arrived) == before


def paired_line(api: TestClient) -> tuple[int, int, int]:
    """A line naming the owner paired with the other bank's movement: that movement, a
    hand entry of the same amount without a line, and the line's id, which the hand
    entry is offered to join."""
    (arrived,) = caixabank(api, (date(2026, 11, 5), "Ingreso", "Ahorro", 141.5, 50.0))[
        "movements_created"
    ]
    openbank(api, sent_to_myself("-141,50"))
    entered = api.post(
        "/api/movements",
        json={"account": "Openbank", "amount_cents": -14150, "date": "2026-11-05"},
    ).json()["id"]
    (account,) = [
        a
        for a in api.get("/api/reconciliation", params={"month": "2026-11"}).json()[
            "accounts"
        ]
        if a["account"] == "Openbank"
    ]
    (unmatched,) = [m for m in account["movements_without_line"] if m["id"] == entered]
    return arrived, entered, unmatched["lines_to_join"][0]["id"]


def test_joining_by_hand_a_line_paired_with_the_other_banks_movement_is_refused(
    api: TestClient,
) -> None:
    arrived, entered, line = paired_line(api)
    before = movement(api, arrived)

    answer = api.post(f"/api/movements/{entered}/join", json={"line_id": line})

    assert answer.status_code == 409
    assert "otro banco" in answer.json()["detail"]
    assert movement(api, arrived) == before


def test_marking_a_line_paired_with_the_other_banks_movement_is_refused(
    api: TestClient,
) -> None:
    arrived, _, line = paired_line(api)
    before = movement(api, arrived)

    answer = api.put(f"/api/statement-lines/{line}/kind", json={"kind": "settlement"})

    assert answer.status_code == 409
    assert "otro banco" in answer.json()["detail"]
    assert movement(api, arrived) == before


def test_marking_a_line_whose_transfer_has_a_created_side_deletes_both_sides(
    api: TestClient,
) -> None:
    (created,) = openbank(api, sent_to_myself("-141,50"))["movements_created"]
    side = movement(api, created)["transfer"]["pair_id"]
    entered = api.post(
        "/api/movements",
        json={"account": "Openbank", "amount_cents": -14150, "date": "2026-11-05"},
    ).json()["id"]
    (account,) = [
        a
        for a in api.get("/api/reconciliation", params={"month": "2026-11"}).json()[
            "accounts"
        ]
        if a["account"] == "Openbank"
    ]
    (unmatched,) = [m for m in account["movements_without_line"] if m["id"] == entered]
    line = unmatched["lines_to_join"][0]["id"]

    answer = api.put(f"/api/statement-lines/{line}/kind", json={"kind": "settlement"})

    assert answer.status_code == 200
    assert api.get(f"/api/movements/{created}").status_code == 404
    assert api.get(f"/api/movements/{side}").status_code == 404


def test_a_line_naming_the_owner_separated_from_a_wrong_join_is_a_transfer(
    api: TestClient,
) -> None:
    entered = api.post(
        "/api/movements",
        json={"account": "Openbank", "amount_cents": -14150, "date": "2026-11-05"},
    ).json()["id"]
    assert openbank(api, sent_to_myself("-141,50"))["lines_joined"] == 1

    separated = api.post(f"/api/movements/{entered}/unjoin").json()

    line = movement(api, separated["movement_created"])
    assert line["transfer"]["other_account"] == "Inversiones"
    assert line["proposal"]["basis"] == "own_transfer"


def test_without_the_owners_name_a_line_stays_an_expense(
    store_path: Path, ai: FakeAI, clock: Clock
) -> None:
    with TestClient(demo_app(store_path, ai, clock)) as plain:
        (created,) = openbank(plain, sent_to_myself("-141,50"))["movements_created"]

        assert movement(plain, created)["transfer"] is None
