"""On join the movement is refreshed from its line: its date worked out again, the
line's texts where it has none, and, if still pending, the owner's rules run again on
the statement text. Hand entries and a transfer's created side join like a captured
movement, so nothing is duplicated."""

from collections.abc import Callable
from typing import Any

import httpx2
from conftest import (
    BIZUM_PURCHASE,
    BIZUM_RECEIVED,
    CARD_PURCHASE,
    openbank_account_file,
    upload,
)
from fastapi.testclient import TestClient
from test_joining_a_line_with_its_movement import LINE
from test_joining_a_notice_with_a_created_side import sent_from_caixabank
from test_managing_expense_rules import add_rule

Capture = Callable[..., httpx2.Response]


def uploaded(api: TestClient, *lines: tuple[str, ...]) -> dict[str, Any]:
    (imported,) = upload(api, ("extracto.xls", openbank_account_file(*lines))).json()[
        "files"
    ]
    assert imported["outcome"] == "imported", imported
    return dict(imported)


def movement(api: TestClient, movement_id: int) -> dict[str, Any]:
    answer: dict[str, Any] = api.get(f"/api/movements/{movement_id}").json()
    return answer


def test_a_hand_entered_bank_expense_joins_its_line_and_none_is_created(
    api: TestClient,
) -> None:
    entered = api.post(
        "/api/movements",
        json={"account": "Openbank", "amount_cents": -1240, "date": "2026-11-06"},
    ).json()["id"]

    imported = uploaded(api, LINE)  # a purchase of 03/11 at SUPERMERCADO EJEMPLO

    assert (imported["lines_joined"], imported["movements_created"]) == (1, [])
    joined = movement(api, entered)
    assert joined["reconciled"] is True
    # The line's day and merchant: the owner typed neither.
    assert (joined["date"], joined["merchant"]) == (
        "2026-11-03",
        "SUPERMERCADO EJEMPLO",
    )


def test_the_created_side_of_a_transfer_joins_its_real_line(api: TestClient) -> None:
    _, created = sent_from_caixabank(api, 26013)
    line = (
        "05/11/2026",
        "05/11/2026",
        "TRANSFERENCIA DE LOPEZ GARCIA ANA, CONCEPTO Traspaso",
        "260,13",
        "9,00",
    )

    imported = uploaded(api, line)

    assert (imported["lines_joined"], imported["movements_created"]) == (1, [])
    joined = movement(api, created)
    assert (joined["reconciled"], joined["date"], joined["memo"]) == (
        True,
        "2026-11-05",
        "Traspaso",
    )


def test_a_notice_with_no_date_takes_the_lines_day_and_keeps_its_own_texts(
    api: TestClient, capture: Capture
) -> None:
    bizum = capture(BIZUM_RECEIVED).json()["movement_id"]  # dated on arrival, 05/11
    line = (
        "05/11/2026",
        "04/11/2026",
        "BIZUM DE ANA L G CONCEPTO Cena",
        "25,00",
        "9,00",
    )

    uploaded(api, line)

    joined = movement(api, bizum)
    assert (joined["date"], joined["contact"], joined["memo"]) == (
        "2026-11-04",
        "Ana López G.",
        "Cena",
    )


def test_a_notice_dated_in_its_text_keeps_its_day_and_time(
    api: TestClient, capture: Capture
) -> None:
    purchase = capture(CARD_PURCHASE).json()["movement_id"]  # 03/11 at 13:45

    uploaded(api, LINE)

    joined = movement(api, purchase)
    assert (joined["date"], joined["time"], joined["merchant"]) == (
        "2026-11-03",
        "13:45",
        "SUPERMERCADO EJEMPLO ES",
    )


ONLINE = (
    "05/11/2026",
    "05/11/2026",
    "COMPRA BIZUM TIENDA EJEMPLO ONLINE 2026-11-05 PEDIDO 4455667788",
    "-47,35",
    "9,00",
)


def test_a_pending_movement_the_line_text_gives_a_rule_is_confirmed_by_it(
    api: TestClient, capture: Capture
) -> None:
    purchase = capture(BIZUM_PURCHASE).json()["movement_id"]  # TIENDA EJEMPLO S.L.
    rule_id = add_rule(api, "TIENDA EJEMPLO ONLINE", "Ocio")
    assert movement(api, purchase)["status"] == "pending"

    imported = uploaded(api, ONLINE)

    joined = movement(api, purchase)
    assert (joined["status"], joined["splits"][0]["category"]) == ("confirmed", "Ocio")
    assert joined["proposal"]["basis"] == "rule"
    assert rule_id
    assert api.post(f"/api/changes/{imported['change_id']}/undo").status_code == 200
    assert movement(api, purchase)["status"] == "pending"


def test_a_confirmed_movement_is_never_reclassified_on_join(
    api: TestClient, capture: Capture
) -> None:
    purchase = capture(BIZUM_PURCHASE).json()["movement_id"]
    api.post(f"/api/movements/{purchase}/confirm")
    before = movement(api, purchase)["splits"]
    add_rule(api, "TIENDA EJEMPLO ONLINE", "Ocio")

    uploaded(api, ONLINE)

    assert movement(api, purchase)["splits"] == before
