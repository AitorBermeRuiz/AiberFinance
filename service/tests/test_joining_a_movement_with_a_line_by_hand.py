"""Joining by hand: the owner joins a movement with the statement line the code did not
join it to; the movement the line brought goes, and the join is undone or separated."""

import httpx2
from conftest import CARD_PURCHASE, card_purchase_line, openbank_account_file, upload
from fastapi.testclient import TestClient
from test_flagging_a_movement_without_a_line import UNRELATED
from test_reconciling_a_month import Capture


def uploaded(api: TestClient, *lines: tuple[str, ...]) -> list[int]:
    """The ids of the uploaded lines, oldest first, read from the Reconciliation."""
    (imported,) = upload(api, ("a.xls", openbank_account_file(*lines))).json()["files"]
    assert imported["outcome"] == "imported", imported
    return [int(m) for m in imported["movements_created"]]


def line_of(api: TestClient, movement_id: int) -> int:
    """The id of the line that brought the movement."""
    reconciliation = api.get("/api/reconciliation", params={"month": "2026-11"}).json()
    for account in reconciliation["accounts"]:
        for movement in account["movements_without_line"]:
            for line in movement["lines_to_join"]:
                if line["movement_id"] == movement_id:
                    return int(line["id"])
    raise AssertionError(f"no line brought movement {movement_id}")


def join(api: TestClient, movement_id: int, line_id: int) -> httpx2.Response:
    return api.post(f"/api/movements/{movement_id}/join", json={"line_id": line_id})


def test_a_purchase_joins_by_hand_the_line_whose_movement_goes(
    api: TestClient, capture: Capture
) -> None:
    purchase = capture(CARD_PURCHASE).json()["movement_id"]
    (brought,) = uploaded(api, UNRELATED)

    answer = join(api, purchase, line_of(api, brought))

    assert answer.status_code == 200, answer.text
    assert answer.json()["summary"].startswith("Juntado ")
    movement = api.get(f"/api/movements/{purchase}").json()
    assert (movement["amount_cents"], movement["notice_amount_cents"]) == (-3107, -1240)
    assert movement["reconciled"] is True
    assert api.get(f"/api/movements/{brought}").status_code == 404


def test_joining_by_hand_is_undone(api: TestClient, capture: Capture) -> None:
    purchase = capture(CARD_PURCHASE).json()["movement_id"]
    (brought,) = uploaded(api, UNRELATED)
    joined = join(api, purchase, line_of(api, brought)).json()

    assert api.post(f"/api/changes/{joined['change_id']}/undo").status_code == 200

    movement = api.get(f"/api/movements/{purchase}").json()
    assert (movement["amount_cents"], movement["reconciled"]) == (-1240, False)
    assert api.get(f"/api/movements/{brought}").json()["reconciled"] is True


def test_a_join_by_hand_is_separated(api: TestClient, capture: Capture) -> None:
    purchase = capture(CARD_PURCHASE).json()["movement_id"]
    (brought,) = uploaded(api, UNRELATED)
    join(api, purchase, line_of(api, brought))

    assert api.post(f"/api/movements/{purchase}/unjoin").status_code == 200

    movement = api.get(f"/api/movements/{purchase}").json()
    assert (movement["date"], movement["amount_cents"]) == ("2026-11-03", -1240)


def test_a_line_another_movement_is_joined_to_is_not_joined_again(
    api: TestClient, capture: Capture
) -> None:
    purchase = capture(CARD_PURCHASE).json()["movement_id"]
    exact = card_purchase_line("03/11/2026", "SUPERMERCADO EJEMPLO", "-12,40", "987,60")
    (brought,) = uploaded(api, exact, UNRELATED)
    entered = api.post(
        "/api/movements",
        json={"account": "Openbank", "amount_cents": -3107, "date": "2026-11-04"},
    ).json()["id"]
    taken = line_of(api, brought)
    assert join(api, entered, taken).status_code == 200

    # The purchase has its line; the line has the hand entry.
    assert join(api, purchase, taken).status_code == 409
    other = api.post(
        "/api/movements",
        json={"account": "Openbank", "amount_cents": -501, "date": "2026-11-04"},
    ).json()["id"]
    answer = join(api, other, taken)
    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "Esa línea del extracto ya está juntada con otro movimiento."
    }


def test_money_in_does_not_join_a_line_of_money_out(
    api: TestClient, capture: Capture
) -> None:
    capture(CARD_PURCHASE)  # a movement that lists the line
    (brought,) = uploaded(api, UNRELATED)
    income = api.post(
        "/api/movements",
        json={"account": "Openbank", "amount_cents": 3107, "date": "2026-11-04"},
    ).json()["id"]

    assert join(api, income, line_of(api, brought)).status_code == 409


def test_a_transfer_side_of_another_amount_does_not_join(
    api: TestClient, capture: Capture
) -> None:
    purchase = capture(CARD_PURCHASE).json()["movement_id"]
    turned = api.put(
        f"/api/movements/{purchase}/transfer", json={"account": "Efectivo"}
    )
    assert turned.status_code == 200, turned.text
    (brought,) = uploaded(api, UNRELATED)

    answer = join(api, purchase, line_of(api, brought))

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "Ese movimiento solo se junta con una línea de su mismo importe."
    }
