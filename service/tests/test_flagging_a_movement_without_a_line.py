"""A movement no statement line joined is flagged once a statement of its account covers
five days past its date, for the owner to decide; nothing is ever deleted by itself."""

from typing import Any

from conftest import CARD_PURCHASE, openbank_account_file, upload
from fastapi.testclient import TestClient
from test_reconciling_a_month import Capture, openbank

# A line that joins nothing: another day, text and amount than CARD_PURCHASE's.
UNRELATED = (
    "04/11/2026",
    "04/11/2026",
    "RECIBO GIMNASIO EJEMPLO Nº RECIBO 0000222233 REF. MANDATO ES00ZZZ12345678B",
    "-31,07",
    "956,53",
)


def without_line(api: TestClient, downloaded: str) -> dict[str, Any]:
    upload(api, ("a.xls", openbank_account_file(UNRELATED, downloaded=downloaded)))
    (purchase,) = [
        m for m in openbank(api)["movements_without_line"] if m["amount_cents"] == -1240
    ]
    return dict(purchase)


def test_a_purchase_of_the_3rd_is_not_flagged_by_a_statement_down_to_the_7th(
    api: TestClient, capture: Capture
) -> None:
    capture(CARD_PURCHASE)  # 12,40 € on 03/11

    assert without_line(api, "07/11/2026 9:30h")["flagged"] is False


def test_a_purchase_of_the_3rd_is_flagged_by_a_statement_down_to_the_8th(
    api: TestClient, capture: Capture
) -> None:
    capture(CARD_PURCHASE)

    purchase = without_line(api, "08/11/2026 9:30h")

    assert purchase["flagged"] is True
    # The line it could join: its account's, same direction, near its date.
    (line,) = purchase["lines_to_join"]
    assert {k: line[k] for k in ("date", "amount_cents")} == {
        "date": "2026-11-04",
        "amount_cents": -3107,
    }


def test_a_movement_no_line_joins_is_never_deleted_by_itself(
    api: TestClient, capture: Capture
) -> None:
    purchase = capture(CARD_PURCHASE).json()["movement_id"]

    without_line(api, "30/11/2026 9:30h")

    assert api.get(f"/api/movements/{purchase}").status_code == 200
