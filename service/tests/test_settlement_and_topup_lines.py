"""The credit card settlement and the virtual card top-up are lines of the account that
create no movement (ADR 0004): they count in nothing, and the owner can mark a line of
a wording the code does not know."""

import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any

import httpx2
from conftest import (
    CARD_PURCHASE,
    card_purchase_line,
    openbank_account_file,
    upload,
)
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]
# Newest first, as the bank writes them; each balance the one before plus its amount.
SETTLEMENT = (
    "04/11/2026",
    "04/11/2026",
    "RECOBRO DE LIQUIDACION DE LA TARJETA DE CREDITO 000011112222",
    "-283,50",
    "719,00",
)
TOPUP = (
    "03/11/2026",
    "03/11/2026",
    "CARGA TARJETA VIRTUAL PREPAGO 000011112222",
    "-17,50",
    "1.002,50",
)
# Money that went back from the virtual card to the account: the top-up's opposite.
MONEY_BACK = (
    "03/11/2026",
    "03/11/2026",
    "DESCARGA TARJETA PREPAGO",
    "17,83",
    "1.037,83",
)
UNKNOWN = (
    "02/11/2026",
    "02/11/2026",
    "CARGO POR SERVICIO EJEMPLO",
    "-9,15",
    "1.020,00",
)


def imported(api: TestClient, *lines: tuple[str, ...]) -> dict[str, Any]:
    (file,) = upload(api, ("extracto.xls", openbank_account_file(*lines))).json()[
        "files"
    ]
    assert file["outcome"] == "imported", file
    assert isinstance(file, dict)
    return file


def stored_lines(store_path: Path) -> list[tuple[Any, ...]]:
    """Each line's text start, kind, the kind of card it is for and its movement."""
    with closing(sqlite3.connect(store_path)) as connection:
        return connection.execute(
            "SELECT substr(l.text, 1, 12), l.kind, c.kind, l.movement_id "
            "FROM statement_line l LEFT JOIN card c ON c.id = l.for_card_id "
            "ORDER BY l.position"
        ).fetchall()


def line_id(store_path: Path, text: str) -> int:
    with closing(sqlite3.connect(store_path)) as connection:
        (found,) = connection.execute(
            "SELECT id FROM statement_line WHERE text LIKE ?", (f"{text}%",)
        ).fetchone()
        return int(found)


def mark(api: TestClient, id_: int, kind: str) -> httpx2.Response:
    return api.put(f"/api/statement-lines/{id_}/kind", json={"kind": kind})


def test_a_settlement_line_is_kept_for_the_credit_card_with_no_movement(
    api: TestClient, store_path: Path
) -> None:
    file = imported(api, SETTLEMENT)

    assert file["movements_created"] == []
    assert stored_lines(store_path) == [("RECOBRO DE L", "settlement", "credit", None)]
    assert api.get("/api/inbox").json()["count"] == 0


def test_a_top_up_line_is_kept_for_the_virtual_card_with_no_movement(
    api: TestClient, store_path: Path
) -> None:
    file = imported(api, TOPUP)

    assert file["movements_created"] == []
    assert stored_lines(store_path) == [("CARGA TARJET", "topup", "virtual", None)]


def test_money_taken_back_from_the_virtual_card_is_kept_for_it_with_no_movement(
    api: TestClient, store_path: Path
) -> None:
    file = imported(api, MONEY_BACK)

    assert file["movements_created"] == []
    assert stored_lines(store_path) == [("DESCARGA TAR", "topup", "virtual", None)]
    assert api.get("/api/inbox").json()["count"] == 0


def test_settlements_and_top_ups_change_no_month_total(api: TestClient) -> None:
    before = api.get("/api/budget", params={"month": "2026-11"}).json()

    imported(api, SETTLEMENT, TOPUP)

    assert api.get("/api/budget", params={"month": "2026-11"}).json() == before


def test_only_those_booked_from_the_cards_start_date_count_in_its_figures(
    api: TestClient,
) -> None:
    """The demo's cards start on 01/11/2026, and their opening figures (120,00 unsettled,
    30,00 left) already hold what came before."""

    def line(day: str, text: str, amount: str, balance: str) -> tuple[str, ...]:
        return (day, day, f"{text} 000011112222", amount, balance)

    settlement, topup = SETTLEMENT[2][:-13], TOPUP[2][:-13]
    imported(
        api,
        line("01/11/2026", topup, "-5,00", "1.565,00"),
        line("01/11/2026", settlement, "-20,00", "1.570,00"),
        line("31/10/2026", topup, "-25,00", "1.590,00"),
        line("31/10/2026", settlement, "-90,00", "1.615,00"),
    )

    answer = api.get("/api/reconciliation", params={"month": "2026-11"}).json()

    (card,) = answer["cards"]
    assert card["unsettled_cents"] == 12000 - 2000
    (equation,) = answer["balance_equations"]
    assert (equation["loaded_cents"], equation["left_cents"]) == (500, 3000 + 500)
    assert equation["holds"] is True


def test_the_balance_chain_still_runs_through_them(api: TestClient) -> None:
    imported(api, SETTLEMENT, TOPUP, UNKNOWN)

    answer = api.get("/api/reconciliation", params={"month": "2026-11"}).json()
    (openbank,) = [a for a in answer["accounts"] if a["account"] == "Openbank"]

    assert openbank["no_line_missing"] is True
    # Only the line of the unknown wording has no movement to be missing.
    assert [line["text"] for line in openbank["lines_without_movement"]] == []


def test_a_line_that_created_an_expense_is_marked_a_settlement_and_the_expense_goes(
    api: TestClient, store_path: Path
) -> None:
    imported(api, UNKNOWN)
    assert api.get("/api/inbox").json()["count"] == 1

    answer = mark(api, line_id(store_path, "CARGO POR"), "settlement")

    assert answer.status_code == 200
    assert answer.json()["summary"] == (
        "Marcada como liquidación de la tarjeta la línea «CARGO POR SERVICIO EJEMPLO» de 9,15 €."
    )
    assert api.get("/api/inbox").json()["count"] == 0
    assert stored_lines(store_path) == [("CARGO POR SE", "settlement", "credit", None)]


def test_marking_a_line_as_a_top_up_is_undone_and_gives_the_expense_back(
    api: TestClient, store_path: Path
) -> None:
    imported(api, UNKNOWN)
    marked = mark(api, line_id(store_path, "CARGO POR"), "topup")

    undone = api.post(f"/api/changes/{marked.json()['change_id']}/undo")

    assert undone.status_code == 200
    assert api.get("/api/inbox").json()["count"] == 1
    (kept,) = stored_lines(store_path)
    assert (kept[1], kept[2]) == ("normal", None)
    assert kept[3] is not None  # joined to its expense again


def test_marking_a_line_of_money_that_came_in_says_it_came_back_from_the_card(
    api: TestClient, store_path: Path
) -> None:
    day = "02/11/2026"
    imported(api, (day, day, "ABONO POR SERVICIO EJEMPLO", "9,15", "1.020,00"))

    answer = mark(api, line_id(store_path, "ABONO POR"), "topup")

    assert answer.status_code == 200
    assert answer.json()["summary"] == (
        "Marcada como descarga de la tarjeta virtual la línea "
        "«ABONO POR SERVICIO EJEMPLO» de 9,15 €."
    )


def test_a_line_joined_to_a_movement_it_did_not_create_cannot_be_marked(
    api: TestClient, capture: Capture, store_path: Path
) -> None:
    capture(CARD_PURCHASE)
    imported(
        api,
        card_purchase_line("03/11/2026", "SUPERMERCADO EJEMPLO", "-12,40", "987,60"),
    )

    answer = mark(api, line_id(store_path, "Apple pay"), "settlement")

    assert answer.status_code == 409
    assert api.get("/api/inbox").json()["count"] == 1


def test_a_marked_line_and_a_line_of_an_account_with_no_such_card_are_refused(
    api: TestClient, store_path: Path
) -> None:
    imported(api, SETTLEMENT)
    id_ = line_id(store_path, "RECOBRO")

    assert mark(api, id_, "topup").status_code == 409  # it is a settlement already
    assert mark(api, 9999, "settlement").status_code == 404
    assert mark(api, id_, "normal").status_code == 422


def test_no_answer_shows_the_cards_digits(api: TestClient, store_path: Path) -> None:
    answers = [
        upload(api, ("e.xls", openbank_account_file(SETTLEMENT, TOPUP, UNKNOWN)))
    ]
    answers.append(mark(api, line_id(store_path, "CARGO POR"), "settlement"))
    answers.append(api.get("/api/reconciliation", params={"month": "2026-11"}))
    answers.append(api.get("/api/changes"))

    for answer in answers:
        for last4 in ("0001", "0002"):  # the demo's credit and virtual cards
            assert last4 not in answer.text
