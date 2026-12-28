"""An Openbank credit card file is read without saying which it is, its lines join the
card's purchases, and the card's figures are computed: what is unsettled, and what was
loaded, spent and left on the virtual card (ADR 0004)."""

import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any

import httpx2
import pytest
from conftest import CARD_PURCHASE, openbank_account_file, upload
from fastapi.testclient import TestClient
from openbank_card_files import openbank_card_file

Capture = Callable[..., httpx2.Response]
CREDIT = CARD_PURCHASE.replace("**0000", "**0001").replace(
    "12,40", "11,10"
)  # the demo's credit card
VIRTUAL = CARD_PURCHASE.replace("**0000", "**0002")  # the demo's virtual card
# Made-up figures: 11,10 and 7,35 on credit and 4,10 on the virtual card, a settlement of
# 45,75 and a top-up of 17,50, on top of the demo's opening figures: 120,00 + 18,45 - 45,75 are 92,70 unsettled.
LINES = (
    ("04-11-2026", "00:00", "FARMACIA EJEMPLO", "-7,35"),
    ("03-11-2026", "13:45", "SUPERMERCADO EJEM", "-11,10"),
)
CARD_FILE = openbank_card_file(
    *LINES, total="-18,45", limit="500,00", available="407,30"
)
SETTLEMENT = (
    "05/11/2026",
    "05/11/2026",
    "RECOBRO DE LIQUIDACION DE LA TARJETA DE CREDITO 000011112222",
    "-45,75",
    "1.526,75",
)
TOPUP = (
    "04/11/2026",
    "04/11/2026",
    "CARGA TARJETA VIRTUAL PREPAGO 000011112222",
    "-17,50",
    "1.572,50",
)


def reconciliation(api: TestClient) -> dict[str, Any]:
    answer = api.get("/api/reconciliation", params={"month": "2026-11"})
    assert answer.status_code == 200
    return dict(answer.json())


def stored(store_path: Path, query: str) -> list[tuple[Any, ...]]:
    with closing(sqlite3.connect(store_path)) as connection:
        return connection.execute(query).fetchall()


def test_a_card_file_is_recognised_and_its_lines_are_stored_once(
    api: TestClient, store_path: Path
) -> None:
    first = upload(api, ("tarjeta.xls", CARD_FILE)).json()["files"][0]
    again = upload(api, ("tarjeta.xls", CARD_FILE)).json()["files"][0]

    assert first["outcome"] == "imported"
    assert first["lines_read"] == 2
    assert again["lines_already_uploaded"] == 2
    assert stored(
        store_path,
        "SELECT l.booking_date, l.time, l.balance_cents, c.kind FROM statement_line l "
        "JOIN card c ON c.id = l.card_id ORDER BY l.position",
    ) == [
        ("2026-11-03", "13:45", None, "credit"),
        ("2026-11-04", "00:00", None, "credit"),
    ]
    assert stored(
        store_path, "SELECT total_cents, limit_cents, available_cents FROM statement"
    )[0] == (-1845, 50000, 40730)


def test_a_captured_purchase_joins_its_line_by_a_cut_merchant_name(
    api: TestClient, capture: Capture, store_path: Path
) -> None:
    capture(CREDIT)

    file = upload(api, ("tarjeta.xls", CARD_FILE)).json()["files"][0]

    assert (file["lines_joined"], len(file["movements_created"])) == (1, 1)
    assert stored(
        store_path,
        "SELECT count(*) FROM movement m JOIN card c ON c.id = m.card_id "
        "WHERE c.kind = 'credit'",
    ) == [(2,)]


def test_the_unsettled_amount_is_the_opening_figure_plus_purchases_minus_settlements(
    api: TestClient, capture: Capture
) -> None:
    capture(CREDIT)
    upload(api, ("tarjeta.xls", CARD_FILE))
    upload(api, ("cuenta.xls", openbank_account_file(SETTLEMENT, TOPUP)))

    (card,) = reconciliation(api)["cards"]

    assert card["unsettled_cents"] == 9270
    assert card["unsettled_matches_the_file"] is True  # limit 500,00 minus 407,30


def test_the_virtual_card_shows_what_was_loaded_spent_and_left(
    api: TestClient, capture: Capture
) -> None:
    capture(VIRTUAL.replace("12,40", "4,10"))
    upload(api, ("cuenta.xls", openbank_account_file(SETTLEMENT, TOPUP)))

    (equation,) = reconciliation(api)["balance_equations"]

    assert (
        equation["loaded_cents"],
        equation["spent_cents"],
        equation["left_cents"],
    ) == (
        1750,
        410,
        4340,
    )


def test_money_taken_back_from_the_virtual_card_lowers_what_is_left_on_it(
    api: TestClient,
) -> None:
    back = (
        "05/11/2026",
        "05/11/2026",
        "DESCARGA TARJETA PREPAGO",
        "17,83",
        "1.050,33",
    )
    topup = (*TOPUP[:4], "1.032,50")
    first = ("03/11/2026", "03/11/2026", "CARGO POR SERVICIO", "-540,00", "1.050,00")
    upload(api, ("cuenta.xls", openbank_account_file(back, topup, first)))

    (equation,) = reconciliation(api)["balance_equations"]

    # The demo's virtual card starts with 30,00 on it.
    assert (
        equation["loaded_cents"],
        equation["returned_cents"],
        equation["left_cents"],
    ) == (1750, 1783, 3000 + 1750 - 1783)
    assert equation["holds"] is True


def test_the_balance_equation_adds_up_with_the_bank_the_unsettled_and_the_virtual_card(
    api: TestClient, capture: Capture
) -> None:
    capture(CREDIT)
    capture(VIRTUAL.replace("12,40", "4,10"))
    upload(api, ("tarjeta.xls", CARD_FILE))
    upload(api, ("cuenta.xls", openbank_account_file(SETTLEMENT, TOPUP)))

    (equation,) = reconciliation(api)["balance_equations"]

    assert equation["account"] == "Openbank"
    assert equation["bank_balance_cents"] == 152675
    assert equation["unsettled_cents"] == 9270
    assert equation["left_cents"] == 4340
    # 1.526,75 - 92,70 + 43,40 = 1.477,45: the demo's opening balance less the 18,45
    # and the 4,10 spent on the cards.
    assert equation["system_balance_cents"] == 147745
    assert equation["holds"] is True


def test_the_card_is_squared_by_the_same_checks_but_the_balance_chain(
    api: TestClient, capture: Capture
) -> None:
    capture(CREDIT)
    reaching = openbank_card_file(
        *LINES, total="-18,45", available="407,30", downloaded="06/12/2026 09:30h"
    )
    upload(api, ("tarjeta.xls", reaching))

    (card,) = reconciliation(api)["cards"]

    assert card["card"] == "Tarjeta de crédito"
    assert card["squared"] is True
    assert card["lines_sum_the_file_total"] is True


def test_a_card_purchase_without_its_line_leaves_the_card_not_squared(
    api: TestClient, capture: Capture
) -> None:
    # The day before the line's: on its day, a line of another amount would correct it.
    capture(CREDIT.replace("11,10", "3,15").replace("03/11", "02/11"))
    upload(api, ("tarjeta.xls", CARD_FILE))

    (card,) = reconciliation(api)["cards"]

    assert card["squared"] is False
    assert card["no_movement_without_line"] is False
    assert [m["amount_cents"] for m in card["movements_without_line"]] == [-315]


def test_a_card_line_of_another_amount_corrects_the_purchase_its_merchant_names(
    api: TestClient, capture: Capture
) -> None:
    capture(CREDIT.replace("11,10", "3,15"))

    file = upload(api, ("tarjeta.xls", CARD_FILE)).json()["files"][0]

    assert (file["lines_joined"], file["lines_corrected"]) == (1, 1)
    (card,) = reconciliation(api)["cards"]
    assert card["movements_without_line"] == []
    assert (
        card["unsettled_cents"] == 12000 + 1845
    )  # the line's amount, not the notice's


def test_a_card_line_separated_from_its_purchase_is_a_purchase_of_the_card(
    api: TestClient, capture: Capture
) -> None:
    purchase = capture(CREDIT.replace("11,10", "3,15")).json()["movement_id"]
    upload(api, ("tarjeta.xls", CARD_FILE))

    separated = api.post(f"/api/movements/{purchase}/unjoin").json()

    line = api.get(f"/api/movements/{separated['movement_created']}").json()
    assert (line["card"], line["amount_cents"]) == ("Tarjeta de crédito", -1110)


def test_a_file_that_does_not_sum_its_total_is_not_squared(api: TestClient) -> None:
    wrong = openbank_card_file(*LINES, total="-19,45", available="407,30")
    upload(api, ("tarjeta.xls", wrong))

    (card,) = reconciliation(api)["cards"]

    assert card["lines_sum_the_file_total"] is False


@pytest.mark.parametrize(("total", "sums_it"), [("-43,45", True), ("-44,45", False)])
def test_a_file_that_repeats_uploaded_lines_is_checked_against_its_whole_total(
    api: TestClient, total: str, sums_it: bool
) -> None:
    upload(api, ("tarjeta.xls", CARD_FILE))
    new = ("20-11-2026", "12:00", "CINE EJEMPLO", "-25,00")
    longer = openbank_card_file(
        new, *LINES, total=total, available="336,55", downloaded="06/12/2026 09:30h"
    )
    file = upload(api, ("tarjeta-2.xls", longer)).json()["files"][0]
    assert file["lines_already_uploaded"] == 2

    (card,) = reconciliation(api)["cards"]

    assert card["lines_sum_the_file_total"] is sums_it
    assert card["squared"] is sums_it


def test_no_answer_shows_the_card_number_or_its_digits(
    api: TestClient, capture: Capture
) -> None:
    capture(CREDIT)
    answers = [
        upload(api, ("tarjeta.xls", CARD_FILE)),
        api.get("/api/reconciliation", params={"month": "2026-11"}),
        api.get("/api/statements"),
        api.get("/api/inbox"),
        api.get("/api/changes"),
    ]

    for answer in answers:
        for digits in ("4000 1234 5678 0001", "5678", "0001"):
            assert digits not in answer.text
