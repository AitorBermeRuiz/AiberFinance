"""The upload's summary: per file, what it did to the lines and, per month and expense
category, how much it changed what was spent, with any cap it pushed past."""

import sqlite3
from pathlib import Path
from typing import Any

from conftest import CARD_PURCHASE, FakeAI, openbank_account_file, upload
from fastapi.testclient import TestClient
from test_correcting_the_amount_when_a_line_joins import TIPPED
from test_reconciling_a_month import Capture

DIRECT_DEBIT = (
    "04/11/2026",
    "04/11/2026",
    "RECIBO CINES EJEMPLO S.A. Nº RECIBO 0000444455 REF. MANDATO ES00ZZZ55556666D",
    "-14,73",
    "970,87",
)


def imported(api: TestClient, *lines: tuple[str, ...]) -> dict[str, Any]:
    (answer,) = upload(api, ("a.xls", openbank_account_file(*lines))).json()["files"]
    assert answer["outcome"] == "imported", answer
    return dict(answer)


def test_an_upload_counts_the_amounts_it_corrected_and_what_changed_per_category(
    api: TestClient, capture: Capture
) -> None:
    capture(CARD_PURCHASE)  # 12,40 € on 03/11, proposed in Otros

    answer = imported(api, TIPPED)  # its line, 14,47 €

    assert answer["lines_corrected"] == 1
    assert answer["summary"] == (
        "Subido a.xls a Openbank: 1 línea leída, 1 juntada (1 con el importe "
        "corregido) y 0 movimientos nuevos."
    )
    assert answer["categories_changed"] == [
        {
            "month": "2026-11",
            "category": "Otros",
            "before_cents": 1240,
            "after_cents": 1447,
            "over_cap_cents": None,
        }
    ]


def test_an_upload_that_pushes_ocio_over_its_cap_says_by_how_much(
    api: TestClient, ai: FakeAI, store_path: Path
) -> None:
    with sqlite3.connect(store_path) as connection:
        connection.execute(
            "INSERT INTO cap SELECT id, '2026-01', 1013 FROM category WHERE name = 'Ocio'"
        )
    ai.answer = "Ocio"

    answer = imported(api, DIRECT_DEBIT)

    assert answer["categories_changed"] == [
        {
            "month": "2026-11",
            "category": "Ocio",
            "before_cents": 0,
            "after_cents": 1473,
            "over_cap_cents": 460,
        }
    ]


def test_the_same_file_again_changes_nothing(api: TestClient, ai: FakeAI) -> None:
    ai.answer = "Ocio"
    imported(api, DIRECT_DEBIT)

    again = imported(api, DIRECT_DEBIT)

    assert (again["lines_corrected"], again["categories_changed"]) == (0, [])
