"""Reconciling a month: per bank account, four checks say whether the statements and the
movements agree, and the month is squared only when all four pass."""

from collections.abc import Callable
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
# A purchase of 03/11 booked on 05/11, as the demo's captured notice CARD_PURCHASE.
LINE = card_purchase_line("03/11/2026", "SUPERMERCADO EJEMPLO", "-12,40", "987,60")
REACHES_THE_5TH = "06/12/2026 9:30h"
STOPS_ON_THE_3RD = "03/12/2026 9:30h"


def openbank(api: TestClient, month: str = "2026-11") -> dict[str, Any]:
    answer = api.get("/api/reconciliation", params={"month": month})
    assert answer.status_code == 200
    (account,) = [a for a in answer.json()["accounts"] if a["account"] == "Openbank"]
    assert isinstance(account, dict)
    return account


def squared_month(api: TestClient, capture: Capture) -> int:
    """Its purchase joins its line and the upload reaches the 5th; the purchase's id."""
    purchase = int(capture(CARD_PURCHASE).json()["movement_id"])
    upload(api, ("a.xls", openbank_account_file(LINE, downloaded=REACHES_THE_5TH)))
    return purchase


def test_a_month_with_every_line_joined_and_an_upload_past_the_5th_is_squared(
    api: TestClient, capture: Capture
) -> None:
    squared_month(api, capture)

    assert openbank(api) == {
        "account": "Openbank",
        "squared": True,
        "no_line_missing": True,
        "every_line_has_movement": True,
        "no_movement_without_line": True,
        "uploads_reach_the_5th": True,
        "missing_stretches": [],
        "lines_without_movement": [],
        "movements_without_line": [],
        "corrected_amounts": [],
    }


def test_deleting_a_movement_of_the_month_leaves_its_line_alone_and_not_squared(
    api: TestClient, capture: Capture
) -> None:
    purchase = squared_month(api, capture)
    api.delete(f"/api/movements/{purchase}")

    account = openbank(api)

    assert account["squared"] is False
    assert account["every_line_has_movement"] is False
    assert account["lines_without_movement"] == [
        {
            "id": account["lines_without_movement"][0]["id"],
            "date": "2026-11-05",
            "text": account["lines_without_movement"][0]["text"],
            "amount_cents": -1240,
        }
    ]


def test_an_upload_that_stops_on_the_3rd_does_not_square_the_month(
    api: TestClient, capture: Capture
) -> None:
    capture(CARD_PURCHASE)
    upload(api, ("a.xls", openbank_account_file(LINE, downloaded=STOPS_ON_THE_3RD)))

    account = openbank(api)

    assert account["squared"] is False
    assert account["uploads_reach_the_5th"] is False
    assert account["every_line_has_movement"] is True


def test_a_movement_of_the_month_or_before_with_no_line_is_listed_and_does_not_square(
    api: TestClient, capture: Capture
) -> None:
    squared_month(api, capture)
    api.post(
        "/api/movements",
        json={"account": "Openbank", "amount_cents": -500, "date": "2026-11-02"},
    )

    account = openbank(api)

    assert account["squared"] is False
    assert account["no_movement_without_line"] is False
    assert [m["amount_cents"] for m in account["movements_without_line"]] == [-500]
    assert account["movements_without_line"][0]["date"] == "2026-11-02"
    # A later month sees it too: "from the start date up to that month".
    assert openbank(api, "2026-12")["no_movement_without_line"] is False


def test_a_movement_dated_after_the_month_does_not_count_for_it(
    api: TestClient, capture: Capture
) -> None:
    squared_month(api, capture)
    api.post(
        "/api/movements",
        json={"account": "Openbank", "amount_cents": -500, "date": "2026-11-05"},
    )
    assert openbank(api)["squared"] is False

    assert openbank(api, "2026-10")["no_movement_without_line"] is True


def test_two_uploads_with_a_gap_between_them_show_the_missing_stretch(
    api: TestClient, capture: Capture
) -> None:
    squared_month(api, capture)
    # Its first balance does not follow the last one (987,60 - 10,00 is 977,60).
    later = ("20/11/2026", "20/11/2026", "RECIBO EJEMPLO", "-10,00", "700,00")
    upload(api, ("b.xls", openbank_account_file(later, downloaded=REACHES_THE_5TH)))

    account = openbank(api)

    assert account["no_line_missing"] is False
    assert account["squared"] is False
    assert account["missing_stretches"] == [
        {"after": "2026-11-05", "before": "2026-11-20"}
    ]


def test_two_uploads_that_chain_show_no_missing_stretch(
    api: TestClient, capture: Capture
) -> None:
    squared_month(api, capture)
    later = ("20/11/2026", "20/11/2026", "RECIBO EJEMPLO", "-10,00", "977,60")
    upload(api, ("b.xls", openbank_account_file(later, downloaded=REACHES_THE_5TH)))

    assert openbank(api)["missing_stretches"] == []


def test_cash_investments_and_virtual_card_purchases_never_take_part(
    api: TestClient, capture: Capture
) -> None:
    squared_month(api, capture)
    api.post(
        "/api/movements",
        json={"account": "Efectivo", "amount_cents": -300, "date": "2026-11-02"},
    )
    capture(CARD_PURCHASE.replace("**0000", "**0002"))  # the demo's virtual card

    answer = api.get("/api/reconciliation", params={"month": "2026-11"}).json()

    assert [a["account"] for a in answer["accounts"]] == ["Openbank", "CaixaBank"]
    assert openbank(api)["squared"] is True


def test_an_account_with_no_upload_is_not_squared(api: TestClient) -> None:
    answer = api.get("/api/reconciliation", params={"month": "2026-11"}).json()

    assert answer["month"] == "2026-11"
    assert all(not a["squared"] for a in answer["accounts"])
    assert all(not a["uploads_reach_the_5th"] for a in answer["accounts"])


def test_the_month_is_last_month_when_none_is_given(api: TestClient) -> None:
    assert api.get("/api/reconciliation").json()["month"] == "2026-10"


def test_a_purchase_its_line_corrected_is_listed_until_it_is_separated(
    api: TestClient, capture: Capture
) -> None:
    purchase = int(capture(CARD_PURCHASE).json()["movement_id"])
    tipped = card_purchase_line(
        "03/11/2026", "SUPERMERCADO EJEMPLO", "-14,47", "985,53"
    )
    upload(api, ("a.xls", openbank_account_file(tipped, downloaded=REACHES_THE_5TH)))

    assert openbank(api)["corrected_amounts"] == [
        {
            "id": purchase,
            "date": "2026-11-03",
            "text": "SUPERMERCADO EJEMPLO ES",
            "amount_cents": -1447,
            "notice_amount_cents": -1240,
        }
    ]
    assert openbank(api, "2026-12")["corrected_amounts"] == []

    api.post(f"/api/movements/{purchase}/unjoin")

    assert openbank(api)["corrected_amounts"] == []
