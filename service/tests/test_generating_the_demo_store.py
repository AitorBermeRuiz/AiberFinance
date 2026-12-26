"""The demo store, generated the way make dev and the end-to-end suite do it: by the
script's command line, then read through the API."""

import shutil
import sqlite3
import subprocess
import sys
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from conftest import CAPTURE_TOKEN, NOW
from fastapi.testclient import TestClient

from aiberfinance.api import create_app

GENERATE = Path(__file__).parents[1] / "demo" / "generate.py"


def generate(path: Path, *options: str) -> subprocess.CompletedProcess[str]:
    """Run the script on the tests' fixed day."""
    return subprocess.run(
        [sys.executable, str(GENERATE), "--today", f"{NOW:%Y-%m-%d}", *options, path],
        capture_output=True,
        encoding="utf-8",
    )


# Generated once: the tests that share it only read.
@pytest.fixture(scope="module")
def demo_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("demo") / "demo.db"
    generated = generate(path)
    assert generated.returncode == 0, generated.stderr
    return path


@pytest.fixture
def demo(demo_path: Path) -> Iterator[TestClient]:
    app = create_app(demo_path, capture_token=CAPTURE_TOKEN, now=lambda: NOW)
    with TestClient(app) as client:
        yield client


def test_the_most_recent_purchases_wait_in_the_inbox(demo: TestClient) -> None:
    inbox = demo.get("/api/inbox").json()

    # The made-up purchases repeat an amount in two months by chance: each is a card.
    assert inbox["count"] == 8 + len(inbox["repeat_suggestions"])
    for movement in inbox["movements"]:
        assert movement["date"] < "2026-11-05"  # today is not over yet
        assert movement["amount_cents"] < 0
        assert movement["card"] is not None
        assert "EJEMPLO" in movement["merchant"]
        # Proposed as a captured notice is: every merchant has history by then.
        assert movement["proposal"]["basis"] == "memory"


def spent(api: TestClient, month: str) -> dict[str, int]:
    budget = api.get("/api/budget", params={"month": month}).json()
    return {row["category"]: row["spent_cents"] for row in budget["categories"]}


def test_every_month_of_three_years_spends_in_several_categories(
    demo: TestClient,
) -> None:
    # Generated on 5 November 2026: the whole months from December 2023 to last October.
    whole_months = [
        f"{year}-{month:02d}"
        for year in range(2023, 2027)
        for month in range(1, 13)
        if "2023-12" <= f"{year}-{month:02d}" <= "2026-10"
    ]

    for month in whole_months:
        categories = [name for name, cents in spent(demo, month).items() if cents]
        assert len(categories) >= 4, month
        # Otros stays empty: the end-to-end test tells its own purchase by it.
        assert "Otros" not in categories, month
    assert not any(spent(demo, "2022-04").values())  # before its first Sheets total
    assert not any(spent(demo, "2026-12").values())


# No operation lists confirmed movements yet, so these two tests look in the store.
def test_every_made_up_card_pays_purchases_from_its_own_account(
    demo_path: Path,
) -> None:
    with closing(sqlite3.connect(demo_path)) as connection:
        paid = connection.execute(
            "SELECT DISTINCT card.last4, account.name FROM movement "
            "JOIN card ON card.id = movement.card_id "
            "JOIN account ON account.id = movement.account_id"
        ).fetchall()

    assert set(paid) == {
        ("0000", "Openbank"),
        ("0001", "Openbank"),
        ("0002", "Openbank"),
        ("0003", "CaixaBank"),
    }


def test_every_purchase_but_the_most_recent_ones_is_confirmed(demo_path: Path) -> None:
    with closing(sqlite3.connect(demo_path)) as connection:
        statuses = [
            status
            for (status,) in connection.execute(
                "SELECT status FROM movement ORDER BY date, time, id"
            )
        ]

    assert len(statuses) > 1500  # three years at more than one purchase a day
    assert statuses == ["confirmed"] * (len(statuses) - 8) + ["pending"] * 8


def test_the_demo_has_a_squared_month_and_one_that_is_not(tmp_path: Path) -> None:
    # A month after the account started, so one complete month has gone by.
    path = tmp_path / "later.db"
    assert generate(path, "--today", "2026-12-16").returncode == 0
    app = create_app(path, capture_token=CAPTURE_TOKEN, now=lambda: NOW)

    with TestClient(app) as client:

        def squared(month: str) -> dict[str, bool]:
            answer = client.get("/api/reconciliation", params={"month": month}).json()
            return {a["account"]: a["squared"] for a in answer["accounts"]}

        assert squared("2026-11") == {"Openbank": True, "CaixaBank": False}
        assert squared("2026-12") == {"Openbank": False, "CaixaBank": False}


def test_the_demo_has_one_payment_the_statement_says_did_not_arrive(
    tmp_path: Path,
) -> None:
    # The end-to-end suite's day: the statement is uploaded once a complete month went by.
    path = tmp_path / "later.db"
    assert generate(path, "--today", "2026-12-16").returncode == 0
    app = create_app(path, capture_token=CAPTURE_TOKEN, now=lambda: NOW)

    with TestClient(app) as client:
        recurring = client.get("/api/recurring", params={"month": "2026-12"}).json()

    missed = [
        p["display_name"] for p in recurring["payments"] if p["status"] == "missed"
    ]
    assert missed == ["Academia"]


def dump(path: Path) -> list[str]:
    with closing(sqlite3.connect(path)) as connection:
        return list(connection.iterdump())


def test_the_same_seed_gives_the_same_store_and_another_seed_another(
    demo_path: Path, tmp_path: Path
) -> None:
    # Local development, the end-to-end suite and the benchmark share the default seed.
    assert generate(tmp_path / "again.db").returncode == 0
    assert generate(tmp_path / "other.db", "--seed", "2").returncode == 0

    assert dump(tmp_path / "again.db") == dump(demo_path)
    assert dump(tmp_path / "other.db") != dump(demo_path)


def test_a_store_that_already_exists_is_left_as_it_is(
    demo_path: Path, tmp_path: Path
) -> None:
    existing = tmp_path / "existing.db"
    shutil.copy(demo_path, existing)

    refused = generate(existing)

    assert refused.returncode != 0
    assert "already exists" in refused.stderr
    assert existing.read_bytes() == demo_path.read_bytes()


def test_the_demo_has_recurring_payments_in_each_state(demo: TestClient) -> None:
    recurring = demo.get("/api/recurring", params={"month": "2026-11"}).json()

    # The direct debit only arrives with the CaixaBank statement; the others are charged by
    # the debit card, so which have arrived depends on the day the store is made.
    states = {p["display_name"]: p["status"] for p in recurring["payments"]}
    assert list(states) == [
        "Préstamo",
        "Academia",
        "Streaming",
        "Seguro del piso",
        "Comunidad",
        "Luz",
    ]
    assert states["Luz"] == "expected"
    assert {p["display_name"] for p in recurring["payments"] if p["flat"]} == {
        "Préstamo",
        "Seguro del piso",
        "Comunidad",
    }
    assert [(p["display_name"], p["month"]) for p in recurring["yearly"]] == [
        ("Seguro", 3),
        ("IBI", 5),
    ]


def test_every_expense_category_has_a_cap_and_ocio_changed_part_way(
    demo: TestClient,
) -> None:
    now = demo.get("/api/budget", params={"month": "2026-10"}).json()["categories"]
    assert all(row["cap_cents"] is not None for row in now)
    ocio = {
        month: next(
            r["cap_cents"]
            for r in demo.get("/api/budget", params={"month": month}).json()[
                "categories"
            ]
            if r["category"] == "Ocio"
        )
        for month in ("2025-01", "2026-10")
    }
    assert ocio == {"2025-01": 18340, "2026-10": 24175}


def test_the_months_before_the_purchases_are_sheets_totals(demo: TestClient) -> None:
    def marked(year: int) -> list[bool]:
        months = demo.get("/api/budget/year", params={"year": year}).json()["months"]
        return [m["sheets"] for m in months]

    # The purchases start in November 2023: a year with nothing else, and one they share.
    assert marked(2022) == [False] * 4 + [True] * 8
    assert marked(2023) == [True] * 10 + [False] * 2
    assert not any(marked(2024))


def flat_month(demo: TestClient, month: str) -> dict[str, Any]:
    flat_id = demo.get("/api/assets").json()["assets"][0]["id"]
    return demo.get(f"/api/assets/{flat_id}/month", params={"month": month}).json()  # type: ignore[no-any-return]


def test_the_demo_flat_has_a_normal_month_a_yearly_one_a_bill_paid_back_and_one_without_rent(
    demo: TestClient,
) -> None:
    normal = flat_month(demo, "2026-10")
    assert normal["collected_cents"] == 64000
    assert [p["name"] for p in normal["paid"]] == [
        "Préstamo",
        "Seguro del piso",
        "Comunidad",
    ]
    assert not any(p["yearly"] for p in normal["paid"])

    yearly = flat_month(demo, "2026-05")
    assert [p["name"] for p in yearly["paid"] if p["yearly"]] == ["IBI"]

    advanced = flat_month(demo, "2026-06")
    bill = next(p for p in advanced["paid"] if p["name"] == "LUZ DEL PISO EJEMPLO ES")
    assert (bill["cents"], bill["cost_cents"], bill["refunded_cents"]) == (
        0,
        6200,
        6200,
    )
    assert advanced["paid_cents"] == normal["paid_cents"]

    empty = flat_month(demo, "2026-08")
    assert empty["collected"] == [] and empty["rent_not_collected"] is True
    assert empty["result_cents"] == -empty["paid_cents"] < 0
