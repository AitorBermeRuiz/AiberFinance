"""Uploading a CaixaBank account statement: the binary Excel is recognised by itself, and
each line is kept once, joins the movement an alert email brought or brings one, and
keeps its balance for the balance chain."""

import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import date
from pathlib import Path
from typing import Any

import httpx2
from caixabank_files import (
    CAIXABANK_ACCOUNT_NUMBER,
    PAYER_CODE,
    Line,
    caixabank_account_file,
)
from conftest import CAIXABANK_TRANSFER, upload
from fastapi.testclient import TestClient
from test_capturing_a_notice import assert_nowhere

Capture = Callable[..., httpx2.Response]
FILE_NAME = "Movimientos_cuenta_caixa.xls"
# Newest first, each balance the one before plus its amount, as the bank writes them.
SAVINGS: Line = (date(2026, 11, 5), "ahorro casa", "Aitor OpenBank", -260.0, 1240.0)
PAYROLL: Line = (
    date(2026, 11, 3),
    "NOMINA TRF",
    f"{PAYER_CODE}-EMPRESA EJEMPLO S.A.",
    2000.0,
    1500.0,
)
RECEIPT: Line = (
    date(2026, 11, 3),
    "RECIBO UNICO SEGUROS EJEMPLO",
    "CUOTA AGRUPADA SEGUROS EJEMPLO 01-11-2026",
    -41.37,
    -500.0,
)


def imported(api: TestClient, *lines: Line) -> dict[str, Any]:
    (file,) = upload(api, (FILE_NAME, caixabank_account_file(*lines))).json()["files"]
    assert file["outcome"] == "imported", file
    assert isinstance(file, dict)
    return file


def inbox(api: TestClient) -> list[dict[str, Any]]:
    movements = api.get("/api/inbox").json()["movements"]
    assert isinstance(movements, list)
    return movements


def test_a_caixabank_file_is_recognised_by_itself_and_summarised(
    api: TestClient,
) -> None:
    file = imported(api, SAVINGS, PAYROLL, RECEIPT)

    assert file["summary"] == (
        f"Subido {FILE_NAME} a CaixaBank: 3 líneas leídas, 0 juntadas y "
        "3 movimientos nuevos."
    )
    assert api.get("/api/statements").json()["statements"][0]["account"] == "CaixaBank"


def test_uploading_the_same_file_again_adds_no_line(api: TestClient) -> None:
    imported(api, SAVINGS, PAYROLL)

    again = imported(api, SAVINGS, PAYROLL)

    assert (again["lines_already_uploaded"], again["movements_created"]) == (2, [])


def test_a_line_joins_the_movement_its_alert_email_brought(
    api: TestClient, capture: Capture
) -> None:
    # The alert: a transfer of 260,00 EUR on 05-11-26, "ahorro casa".
    assert capture(CAIXABANK_TRANSFER, source="caixabank").json()["status"] == "created"

    file = imported(api, SAVINGS)

    assert (file["lines_joined"], file["movements_created"]) == (1, [])


def test_a_line_that_joins_nothing_becomes_a_movement_classified_like_a_notice(
    api: TestClient,
) -> None:
    imported(api, PAYROLL, RECEIPT)

    by_memo = {m["memo"] or m["merchant"]: m for m in inbox(api)}

    payroll = by_memo["NOMINA TRF"]
    assert (payroll["contact"], payroll["amount_cents"]) == (
        "EMPRESA EJEMPLO S.A.",
        200000,
    )
    # The date the text writes, not the day the bank booked it.
    receipt = by_memo["RECIBO UNICO SEGUROS EJEMPLO"]
    assert (receipt["date"], receipt["amount_cents"]) == ("2026-11-01", -4137)


def test_a_transfer_line_names_its_recipient_and_the_memo_the_owner_wrote(
    api: TestClient,
) -> None:
    imported(api, SAVINGS)

    (movement,) = inbox(api)

    assert (movement["contact"], movement["memo"]) == ("Aitor OpenBank", "ahorro casa")


def test_no_long_number_of_the_file_is_stored_or_returned(
    api: TestClient, store_path: Path
) -> None:
    answers = [
        upload(api, (FILE_NAME, caixabank_account_file(SAVINGS, PAYROLL, RECEIPT)))
    ]
    answers.append(api.get("/api/inbox"))
    answers.append(api.get("/api/statements"))

    for number in (CAIXABANK_ACCOUNT_NUMBER, PAYER_CODE):
        assert_nowhere(number, answers, store_path)


def test_each_line_keeps_the_balance_after_it_for_the_balance_chain(
    api: TestClient, store_path: Path
) -> None:
    imported(api, SAVINGS, PAYROLL, RECEIPT)

    with closing(sqlite3.connect(store_path)) as connection:
        kept = connection.execute(
            "SELECT booking_date, amount_cents, balance_cents FROM statement_line "
            "ORDER BY position"
        ).fetchall()

    # Oldest first, and each balance is the one before plus the line's amount.
    assert kept == [
        ("2026-11-03", -4137, -50000),
        ("2026-11-03", 200000, 150000),
        ("2026-11-05", -26000, 124000),
    ]
