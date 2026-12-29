import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import httpx2
from conftest import BIZUM_NO_MEMO, BIZUM_RECEIVED, CARD_PURCHASE, TRANSFER_RECEIVED
from fastapi.testclient import TestClient

from aiberfinance.api import create_app

Capture = Callable[..., httpx2.Response]


def set_cap(store_path: Path, category: str, from_month: str, cents: int) -> None:
    with sqlite3.connect(store_path) as connection:
        connection.execute(
            "INSERT INTO cap (category_id, from_month, amount_cents) "
            "VALUES ((SELECT id FROM category WHERE name = ?), ?, ?)",
            (category, from_month, cents),
        )


def budget(api: TestClient, month: str) -> dict[str, Any]:
    return cast(dict[str, Any], api.get("/api/budget", params={"month": month}).json())


def row(api: TestClient, month: str, category: str) -> dict[str, Any]:
    [found] = [c for c in budget(api, month)["categories"] if c["category"] == category]
    return cast(dict[str, Any], found)


def test_a_month_keeps_the_cap_in_force_when_it_was_set(
    api: TestClient, store_path: Path
) -> None:
    set_cap(store_path, "Ocio", "2026-01", 18340)
    set_cap(store_path, "Ocio", "2026-06", 24175)

    assert row(api, "2026-03", "Ocio")["cap_cents"] == 18340
    assert row(api, "2026-07", "Ocio")["cap_cents"] == 24175


def test_a_category_without_a_cap_that_month_shows_none_not_zero(
    api: TestClient, store_path: Path
) -> None:
    # The demo's caps all start in 2020.
    assert row(api, "2019-12", "Ocio")["cap_cents"] is None
    assert row(api, "2019-12", "Ocio")["year_to_date_cap_cents"] == 0


def test_the_net_still_to_review_is_part_of_spent_and_counted_once(
    api: TestClient, capture: Capture
) -> None:
    capture(CARD_PURCHASE.replace("12,40", "40,10"))
    capture(BIZUM_NO_MEMO)  # a pending refund of 25,00

    otros = row(api, "2026-11", "Otros")
    assert otros["spent_cents"] == 1510
    assert otros["net_to_review_cents"] == 1510
    assert otros["pending_count"] == 1
    block = budget(api, "2026-11")["personal"]
    assert block["spent_cents"] == 1510
    assert block["net_to_review_cents"] == 1510


def test_a_confirmed_expense_has_nothing_to_review(
    api: TestClient, capture: Capture
) -> None:
    movement = capture(CARD_PURCHASE).json()["movement_id"]
    api.post(f"/api/movements/{movement}/confirm")

    otros = row(api, "2026-11", "Otros")
    assert (otros["spent_cents"], otros["net_to_review_cents"]) == (1240, 0)
    assert otros["pending_count"] == 0


def test_an_incoming_payment_leaves_every_spent_unchanged(
    api: TestClient, capture: Capture
) -> None:
    before = budget(api, "2026-11")

    capture(TRANSFER_RECEIVED)
    capture(BIZUM_RECEIVED)

    assert budget(api, "2026-11") == before


def test_the_year_to_date_adds_spent_and_caps_from_january(
    api: TestClient, store_path: Path, capture: Capture
) -> None:
    set_cap(store_path, "Otros", "2026-01", 5000)
    set_cap(store_path, "Otros", "2026-10", 7000)
    capture(CARD_PURCHASE.replace("03/11", "30/10").replace("12,40", "7,00"))
    capture(CARD_PURCHASE)

    otros = row(api, "2026-11", "Otros")
    assert otros["year_to_date_spent_cents"] == 1940
    # Jan to Sep at 50, Oct and Nov at 70.
    assert otros["year_to_date_cap_cents"] == 9 * 5000 + 2 * 7000


def test_the_description_comes_with_the_category(api: TestClient) -> None:
    assert row(api, "2026-11", "Ropa")["description"] == "Ropa y calzado."


def test_the_personal_block_adds_the_caps_of_the_listed_categories(
    api: TestClient, store_path: Path
) -> None:
    startup_total = 123340  # the nine caps of the demo's start-up data
    assert budget(api, "2026-11")["personal"]["budget_cents"] == startup_total

    set_cap(store_path, "Ocio", "2026-06", 24175)  # replaces 183,40

    assert budget(api, "2026-11")["personal"]["budget_cents"] == startup_total + 5835


def test_the_month_is_squared_only_when_the_reconciliation_says_so(
    api: TestClient,
) -> None:
    # No statement at all: no account is squared.
    assert budget(api, "2026-10")["personal"]["squared"] is False


def test_a_store_with_no_bank_account_or_card_is_not_squared(tmp_path: Path) -> None:
    empty = tmp_path / "empty.db"
    with TestClient(create_app(empty, capture_token="token")) as client:
        assert budget(client, "2026-10")["personal"]["squared"] is False
