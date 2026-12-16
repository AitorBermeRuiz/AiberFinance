"""Moving a movement to the account it belongs to: a movement no line of its account
joins may be another account's. It moves as it is, without the card, which is the
first account's."""

from conftest import CARD_PURCHASE
from fastapi.testclient import TestClient
from test_reconciling_a_month import Capture


def test_a_purchase_moves_to_another_account_without_its_card_and_is_undone(
    api: TestClient, capture: Capture
) -> None:
    purchase = capture(CARD_PURCHASE).json()["movement_id"]

    answer = api.put(f"/api/movements/{purchase}/account", json={"account": "Efectivo"})

    assert answer.status_code == 200, answer.text
    assert answer.json()["summary"].startswith("Movido a Efectivo ")
    moved = api.get(f"/api/movements/{purchase}").json()
    assert (moved["account"], moved["card"], moved["amount_cents"]) == (
        "Efectivo",
        None,
        -1240,
    )

    assert (
        api.post(f"/api/changes/{answer.json()['change_id']}/undo").status_code == 200
    )
    back = api.get(f"/api/movements/{purchase}").json()
    assert (back["account"], back["card"]) == ("Openbank", "Tarjeta de débito")


def test_a_movement_is_not_moved_to_its_own_account_nor_one_that_does_not_exist(
    api: TestClient, capture: Capture
) -> None:
    purchase = capture(CARD_PURCHASE).json()["movement_id"]

    for account, why in (
        ("Openbank", "Ese movimiento ya es de Openbank."),
        ("Cuenta inventada", "No hay ninguna cuenta «Cuenta inventada»."),
    ):
        answer = api.put(
            f"/api/movements/{purchase}/account", json={"account": account}
        )
        assert (answer.status_code, answer.json()) == (422, {"detail": why})


def test_a_transfer_side_is_not_moved(api: TestClient, capture: Capture) -> None:
    purchase = capture(CARD_PURCHASE).json()["movement_id"]
    api.put(f"/api/movements/{purchase}/transfer", json={"account": "Efectivo"})

    answer = api.put(
        f"/api/movements/{purchase}/account", json={"account": "CaixaBank"}
    )

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "Un lado de un traspaso no se mueve: deshaz el traspaso antes."
    }
