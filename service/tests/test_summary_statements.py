"""The Summary answers "does this match the bank?": the bank's balance, whether the month is
squared and how far the statements reach, apart from what is left to review."""

from collections.abc import Callable
from datetime import date
from typing import Any

import httpx2
from caixabank_files import Line, caixabank_account_file
from conftest import CARD_PURCHASE, openbank_account_file, upload
from fastapi.testclient import TestClient
from test_reconciling_a_month import (
    LINE,
    REACHES_THE_5TH,
    STOPS_ON_THE_3RD,
    squared_month,
)

Capture = Callable[..., httpx2.Response]
# Newest first, as the bank writes them: a day, two texts, an amount and the balance after.
SAVINGS: Line = (date(2026, 11, 5), "ahorro casa", "Aitor OpenBank", -260.0, 1240.0)


def imported(api: TestClient, *lines: Line) -> None:
    (file,) = upload(api, ("caixa.xls", caixabank_account_file(*lines))).json()["files"]
    assert file["outcome"] == "imported", file


def summary(api: TestClient, month: str = "2026-11") -> dict[str, Any]:
    answer = api.get("/api/summary", params={"month": month})
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body


def test_the_summary_carries_the_reconciliations_own_figures(
    api: TestClient, capture: Capture
) -> None:
    squared_month(api, capture)

    reconciliation = api.get("/api/reconciliation", params={"month": "2026-11"}).json()

    assert summary(api)["reconciliation"] == reconciliation
    (equation,) = reconciliation["balance_equations"]
    assert equation["bank_balance_cents"] == 98760  # the line's balance, 987,60


def test_the_statements_reach_the_day_the_upload_covers(
    api: TestClient, capture: Capture
) -> None:
    capture(CARD_PURCHASE)
    upload(api, ("a.xls", openbank_account_file(LINE, downloaded=REACHES_THE_5TH)))

    assert summary(api)["statements_until"] == "2026-12-06"
    # The demo's CaixaBank has no statement, so the month as a whole is not squared.
    assert summary(api)["squared"] is False


def test_statements_that_stop_on_the_3rd_are_reported_as_such(
    api: TestClient, capture: Capture
) -> None:
    capture(CARD_PURCHASE)
    upload(api, ("a.xls", openbank_account_file(LINE, downloaded=STOPS_ON_THE_3RD)))

    assert summary(api)["statements_until"] == "2026-12-03"


def test_without_any_statement_nothing_is_squared_and_nothing_reaches(
    api: TestClient,
) -> None:
    body = summary(api)

    assert body["squared"] is False
    assert body["statements_until"] is None


def test_an_account_without_cards_shows_its_bank_balance_but_not_in_the_reconciliation(
    api: TestClient,
) -> None:
    imported(api, SAVINGS)

    equations = {e["account"]: e for e in summary(api)["balance_equations"]}

    assert equations["CaixaBank"]["bank_balance_cents"] == 124000
    assert equations["CaixaBank"]["unsettled_cents"] == 0
    reconciliation = api.get("/api/reconciliation", params={"month": "2026-11"}).json()
    assert "CaixaBank" not in [
        e["account"] for e in reconciliation["balance_equations"]
    ]


def test_pending_movements_do_not_change_the_squared_state(
    api: TestClient, capture: Capture
) -> None:
    before = summary(api)["squared"]
    capture(CARD_PURCHASE)  # a pending movement to review

    assert summary(api)["squared"] == before
