"""Undoing an upload removes its statement, its lines and the joins it made, unless a
later change relies on them."""

from collections.abc import Callable

import httpx2
from conftest import CARD_PURCHASE, card_purchase_line, openbank_account_file, upload
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]
LINE = card_purchase_line("03/11/2026", "SUPERMERCADO EJEMPLO", "-12,40", "987,60")
FILE = ("extracto.xls", openbank_account_file(LINE))
SUMMARY = (
    "Subido extracto.xls a Openbank: 1 línea leída, 1 juntada y 0 movimientos nuevos."
)


def uploaded(api: TestClient) -> dict[str, object]:
    (imported,) = upload(api, FILE).json()["files"]
    return dict(imported)


def test_undoing_an_upload_removes_its_lines_and_joins(
    api: TestClient, capture: Capture
) -> None:
    capture(CARD_PURCHASE)
    change_id = uploaded(api)["change_id"]

    answer = api.post(f"/api/changes/{change_id}/undo")

    assert answer.status_code == 200
    assert answer.json()["summary"] == f"Deshecho: {SUMMARY}"
    assert api.get("/api/statements").json()["statements"] == []
    # The line is new again, and the movement free to join it.
    again = uploaded(api)
    assert (again["lines_already_uploaded"], again["lines_joined"]) == (0, 1)


def test_an_upload_whose_joined_movement_changed_afterwards_is_not_undone(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    change_id = uploaded(api)["change_id"]
    api.post(f"/api/movements/{movement_id}/confirm")

    answer = api.post(f"/api/changes/{change_id}/undo")

    assert answer.status_code == 409
    assert answer.json()["detail"] == (
        "No se puede deshacer: el movimiento ha cambiado después de ese cambio."
    )


def test_an_upload_whose_lines_a_later_upload_holds_is_not_undone(
    api: TestClient,
) -> None:
    change_id = uploaded(api)["change_id"]
    uploaded(api)

    answer = api.post(f"/api/changes/{change_id}/undo")

    assert answer.status_code == 409
    assert answer.json()["detail"] == (
        "No se puede deshacer: un cambio posterior usa líneas de ese extracto."
    )
    assert len(api.get("/api/statements").json()["statements"]) == 2


def test_a_joined_movement_is_deleted_and_its_delete_undone(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    upload_id = uploaded(api)["change_id"]

    deleted = api.delete(f"/api/movements/{movement_id}")
    undone = api.post(f"/api/changes/{deleted.json()['change_id']}/undo")

    assert (deleted.status_code, undone.status_code) == (200, 200)
    assert api.get(f"/api/movements/{movement_id}").status_code == 200
    # The delete touched the upload's line, so the upload is not undone under it.
    assert api.post(f"/api/changes/{upload_id}/undo").status_code == 409


def test_an_upload_whose_new_movement_a_later_payment_pays_back_is_not_undone(
    api: TestClient,
) -> None:
    debit = ("05/11/2026", "04/11/2026", "CARGO POR SERVICIO EJEMPLO", "-7,25", "9,00")
    (imported,) = upload(api, ("extracto.xls", openbank_account_file(debit))).json()[
        "files"
    ]
    (created,) = imported["movements_created"]
    # Money in by hand the next day, with no category: the code takes it for a refund.
    paying = api.post(
        "/api/movements",
        json={"account": "Efectivo", "amount_cents": 55, "date": "2026-11-04"},
    ).json()["splits"]
    assert [s["refund_of"] for s in paying] == [created]

    answer = api.post(f"/api/changes/{imported['change_id']}/undo")

    assert answer.status_code == 409
    assert answer.json()["detail"] == (
        "No se puede deshacer: un pago posterior es el reembolso de un movimiento "
        "de ese cambio."
    )
    assert api.get(f"/api/movements/{created}").status_code == 200
