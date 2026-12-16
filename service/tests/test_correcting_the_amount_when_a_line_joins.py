"""A line whose amount no movement has joins the one movement of its card, day and
merchant, if there is exactly one (a pre-authorisation, a tip): the movement takes the
statement's amount and keeps the notice's."""

from typing import Any

from conftest import CARD_PURCHASE, card_purchase_line, openbank_account_file, upload
from fastapi.testclient import TestClient
from test_joining_a_line_with_its_movement import Capture

# The purchase of CARD_PURCHASE (12,40 € at SUPERMERCADO EJEMPLO ES on 03/11), with a tip.
TIPPED = card_purchase_line("03/11/2026", "SUPERMERCADO EJEMPLO", "-14,47", "985,53")


def uploaded(api: TestClient, *lines: tuple[str, ...]) -> dict[str, Any]:
    (imported,) = upload(api, ("extracto.xls", openbank_account_file(*lines))).json()[
        "files"
    ]
    assert imported["outcome"] == "imported", imported
    return dict(imported)


def captured(api: TestClient, capture: Capture, notice: str = CARD_PURCHASE) -> int:
    capture(notice)
    return max(int(m["id"]) for m in api.get("/api/inbox").json()["movements"])


def spent(api: TestClient, category: str) -> int:
    budget = api.get("/api/budget", params={"month": "2026-11"}).json()
    return next(
        int(c["spent_cents"]) for c in budget["categories"] if c["category"] == category
    )


def test_a_purchase_joins_its_line_of_another_amount_and_takes_it(
    api: TestClient, capture: Capture
) -> None:
    purchase = captured(api, capture)
    category = api.get(f"/api/movements/{purchase}").json()["splits"][0]["category"]
    assert api.post(f"/api/movements/{purchase}/confirm").status_code == 200
    before = spent(api, category)

    imported = uploaded(api, TIPPED)

    assert (imported["lines_joined"], imported["movements_created"]) == (1, [])
    movement = api.get(f"/api/movements/{purchase}").json()
    assert movement["amount_cents"] == -1447
    assert movement["notice_amount_cents"] == -1240
    assert [s["amount_cents"] for s in movement["splits"]] == [1447]
    assert movement["reconciled"] is True
    assert spent(api, category) == before - 1240 + 1447


def test_two_purchases_of_that_card_day_and_merchant_join_neither(
    api: TestClient, capture: Capture
) -> None:
    first = captured(api, capture)
    second = captured(api, capture, CARD_PURCHASE.replace("13:45", "13:52"))

    imported = uploaded(api, TIPPED)

    assert imported["lines_joined"] == 0
    assert len(imported["movements_created"]) == 1
    for purchase in (first, second):
        assert api.get(f"/api/movements/{purchase}").json()["amount_cents"] == -1240


def test_a_purchase_of_another_day_or_merchant_keeps_its_amount(
    api: TestClient, capture: Capture
) -> None:
    captured(api, capture)
    other_day = card_purchase_line(
        "02/11/2026", "SUPERMERCADO EJEMPLO", "-14,47", "985,53"
    )
    other_shop = card_purchase_line(
        "03/11/2026", "FERRETERIA EJEMPLO", "-14,47", "985,53"
    )

    assert uploaded(api, other_day)["lines_joined"] == 0
    assert uploaded(api, other_shop)["lines_joined"] == 0


def test_a_line_of_the_exact_amount_in_the_same_file_joins_first(
    api: TestClient, capture: Capture
) -> None:
    purchase = captured(api, capture)
    exact = card_purchase_line("03/11/2026", "SUPERMERCADO EJEMPLO", "-12,40", "973,13")

    # The tipped line is older, so it is read first.
    imported = uploaded(api, exact, TIPPED)

    assert imported["lines_joined"] == 1
    movement = api.get(f"/api/movements/{purchase}").json()
    assert (movement["amount_cents"], movement["notice_amount_cents"]) == (-1240, None)


def test_undoing_the_upload_gives_the_purchase_its_amount_back(
    api: TestClient, capture: Capture
) -> None:
    purchase = captured(api, capture)
    imported = uploaded(api, TIPPED)

    assert api.post(f"/api/changes/{imported['change_id']}/undo").status_code == 200

    movement = api.get(f"/api/movements/{purchase}").json()
    assert (movement["amount_cents"], movement["notice_amount_cents"]) == (-1240, None)
    assert [s["amount_cents"] for s in movement["splits"]] == [1240]
