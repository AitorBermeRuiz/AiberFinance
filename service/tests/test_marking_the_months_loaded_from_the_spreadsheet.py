"""The months loaded from the old spreadsheet (Sheets totals): marked wherever they appear,
with no cap, never squared, and out of every average and comparison with system months."""

from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import Any

import httpx2
import pytest
from conftest import NOW, Clock
from fastapi.testclient import TestClient
from test_reading_the_budget_year import row, spend, year_view

from aiberfinance.shared.clock import MADRID
from aiberfinance.store import Store

Capture = Callable[..., httpx2.Response]


def load_total(
    store_path: Path, month: str, category: str, cents: int, asset: int | None = None
) -> None:
    """One total as the private SQL file loads it: a confirmed movement with no text, dated
    on the 1st. cents: below zero for an expense."""
    store = Store(store_path)
    store.add_movement(
        account_id=store.bank_accounts()[0]["id"],
        card_id=None,
        day=date.fromisoformat(f"{month}-01"),
        time=None,
        amount_cents=cents,
        source="sheets",
        category=category,
        asset_id=asset,
        basis=None,
        status="confirmed",
        created_at=datetime(2026, 11, 1, tzinfo=MADRID),
    )


def read(api: TestClient, path: str, **params: Any) -> dict[str, Any]:
    answer = api.get(path, params=params)
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body


@pytest.fixture
def mixed_year(
    api: TestClient, store_path: Path, capture: Capture, clock: Clock
) -> TestClient:
    """2026 with August from the spreadsheet and September from the system."""
    load_total(store_path, "2026-08", "Ocio", -30000)
    load_total(store_path, "2026-08", "Nómina", 180000)
    spend(api, capture, clock, NOW.replace(month=9, day=3), "12,40", "Ocio")
    return api


def test_a_spreadsheet_month_shows_its_income_and_expenses_marked_and_with_no_cap(
    mixed_year: TestClient,
) -> None:
    view = year_view(mixed_year)

    august, september = view["months"][7:9]
    assert (august["sheets"], august["income_cents"], august["expenses_cents"]) == (
        True,
        180000,
        30000,
    )
    assert september["sheets"] is False
    ocio = row(view, "Ocio")["months"]
    assert (ocio[7]["spent_cents"], ocio[7]["cap_cents"]) == (30000, None)
    assert ocio[8]["cap_cents"] == 18340


def test_the_figures_of_a_year_with_system_months_leave_the_spreadsheets_out(
    mixed_year: TestClient,
) -> None:
    view = year_view(mixed_year)

    assert view["only_sheets"] is False
    assert view["figures"]["expenses_cents"] == 1240
    assert view["figures"]["income_cents"] == 0
    assert view["most_spent_month"] == {"month": "2026-09", "expenses_cents": 1240}
    assert [m["cumulative_difference_cents"] for m in view["months"][6:]] == [
        0,
        None,
        -1240,
        -1240,
        None,
    ]


def test_a_year_with_nothing_but_spreadsheet_months_shows_its_own_figures(
    api: TestClient, store_path: Path
) -> None:
    load_total(store_path, "2024-05", "Ocio", -30000)
    load_total(store_path, "2024-06", "Nómina", 180000)

    view = year_view(api, 2024)

    assert view["only_sheets"] is True
    assert view["figures"]["expenses_cents"] == 30000
    assert view["figures"]["income_cents"] == 180000
    assert view["most_spent_month"] == {"month": "2024-05", "expenses_cents": 30000}
    assert view["months"][-1]["cumulative_difference_cents"] == 150000


def test_a_year_in_progress_with_only_spreadsheet_months_closed_has_no_figures_yet(
    api: TestClient, store_path: Path, capture: Capture, clock: Clock
) -> None:
    for month in range(1, 11):
        load_total(store_path, f"2026-{month:02}", "Ocio", -30000)
    spend(api, capture, clock, NOW.replace(month=11, day=3), "12,40", "Ocio")

    view = year_view(api)

    assert view["figures"] is None
    assert view["most_spent_month"] is None


@pytest.mark.parametrize("sheets_month", ["2025-03", "2025-10"])
def test_system_months_are_not_compared_with_the_spreadsheets_of_the_year_before(
    api: TestClient,
    store_path: Path,
    capture: Capture,
    clock: Clock,
    sheets_month: str,
) -> None:
    spend(api, capture, clock, NOW.replace(year=2025, month=4, day=3), "10,00", "Ocio")
    spend(api, capture, clock, NOW.replace(month=9, day=3), "12,40", "Ocio")
    assert year_view(api)["previous_year"]["expenses_cents"] == 1000

    load_total(store_path, sheets_month, "Ocio", -30000)

    assert year_view(api)["previous_year"] is None


def test_two_spreadsheet_years_are_compared_with_each_other(
    api: TestClient, store_path: Path
) -> None:
    load_total(store_path, "2023-03", "Ocio", -5000)  # 2024 has nothing in March
    load_total(store_path, "2023-05", "Ocio", -15000)
    load_total(store_path, "2024-05", "Ocio", -30000)

    assert year_view(api, 2024)["previous_year"]["expenses_cents"] == 20000


def test_the_closed_years_and_their_average_leave_the_spreadsheets_months_out(
    api: TestClient, store_path: Path, capture: Capture, clock: Clock
) -> None:
    load_total(store_path, "2023-05", "Ocio", -99900)
    load_total(store_path, "2024-05", "Ocio", -30000)
    spend(api, capture, clock, NOW.replace(year=2024, month=9, day=3), "20,00", "Ocio")
    spend(api, capture, clock, NOW.replace(year=2025, month=9, day=3), "10,00", "Ocio")

    view = year_view(api)

    assert [
        (y["year"], y["expenses_cents"], y["leaves_out_sheets"])
        for y in view["closed_years"]
    ] == [(2024, 2000, True), (2025, 1000, False)]
    [ocio] = [
        c for c in view["closed_years"][0]["categories"] if c["category"] == "Ocio"
    ]
    assert ocio["spent_cents"] == 2000
    assert view["closed_sheets_years"] == [2023]
    assert view["average_closed_expenses_cents"] == 1000  # 2024 is not whole
    assert view["years"] == [2023, 2024, 2025, 2026]


def test_the_budget_of_a_spreadsheet_month_has_no_cap_and_is_never_squared(
    mixed_year: TestClient,
) -> None:
    august = read(mixed_year, "/api/budget", month="2026-08")

    assert august["sheets"] is True
    assert all(c["cap_cents"] is None for c in august["categories"])
    assert august["personal"]["spent_cents"] == 30000
    assert august["personal"]["budget_cents"] == 0
    assert august["personal"]["surplus_cents"] is None
    assert august["personal"]["squared"] is False
    [ocio] = [c for c in august["categories"] if c["category"] == "Ocio"]
    assert ocio["year_to_date_spent_cents"] == 30000
    assert ocio["year_to_date_cap_cents"] == 0


def test_a_system_month_adds_up_its_year_to_date_without_the_spreadsheets(
    mixed_year: TestClient,
) -> None:
    september = read(mixed_year, "/api/budget", month="2026-09")

    assert september["sheets"] is False
    [ocio] = [c for c in september["categories"] if c["category"] == "Ocio"]
    assert ocio["year_to_date_spent_cents"] == 1240
    assert (
        ocio["year_to_date_cap_cents"] == 18340 * 8
    )  # January to September, no August


def test_the_reconciliation_does_not_list_a_spreadsheet_month_as_not_squared(
    mixed_year: TestClient,
) -> None:
    august = read(mixed_year, "/api/reconciliation", month="2026-08")

    assert august["sheets"] is True
    assert august["accounts"] == [] and august["cards"] == []
    september = read(mixed_year, "/api/reconciliation", month="2026-09")
    assert september["sheets"] is False and september["accounts"] != []


def test_the_summarys_year_marks_them(mixed_year: TestClient) -> None:
    year = read(mixed_year, "/api/summary")["year"]

    assert [m["month"] for m in year if m["sheets"]] == ["2026-08"]
    assert (year[7]["income_cents"], year[7]["expenses_cents"]) == (180000, 30000)


def test_the_flats_year_leaves_them_out_of_its_total_and_average(
    api: TestClient, store_path: Path, capture: Capture, clock: Clock
) -> None:
    flat = api.get("/api/assets").json()["assets"][0]["id"]
    load_total(store_path, "2026-08", "Rentas", 64000, asset=flat)
    load_total(store_path, "2026-08", "Piso", -20000)
    path = f"/api/assets/{flat}/year"

    only_sheets = read(api, path)
    assert (only_sheets["total_cents"], only_sheets["average_cents"]) == (44000, 4400)

    spend(api, capture, clock, NOW.replace(month=9, day=3), "18,00", "Piso")
    mixed = read(api, path)

    assert [m["month"] for m in mixed["months"] if m["sheets"]] == ["2026-08"]
    assert mixed["total_cents"] == -1800
    assert mixed["average_cents"] == round(-1800 / 9)  # January to October, no August


def test_the_flats_month_shows_nothing_planned_when_it_comes_from_the_spreadsheet(
    api: TestClient, store_path: Path
) -> None:
    flat = api.get("/api/assets").json()["assets"][0]["id"]
    load_total(store_path, "2026-08", "Piso", -20000)
    path = f"/api/assets/{flat}/month"

    august = read(api, path, month="2026-08")
    assert august["sheets"] is True and august["planned_cents"] is None
    assert [p["name"] for p in august["paid"]] == ["Total de Sheets"]
    july = read(api, path, month="2026-07")
    assert july["sheets"] is False and july["planned_cents"] == 30000


def test_a_flat_month_with_only_real_movements_counts_beside_the_spreadsheets_totals(
    api: TestClient, store_path: Path, capture: Capture, clock: Clock
) -> None:
    # The flat's movements can come from the statements while the rest is a Sheets total.
    load_total(store_path, "2026-09", "Ocio", -30000)
    spend(api, capture, clock, NOW.replace(month=9, day=3), "18,00", "Piso")
    flat = api.get("/api/assets").json()["assets"][0]["id"]

    year = read(api, f"/api/assets/{flat}/year")

    assert not any(m["sheets"] for m in year["months"])
    assert year["total_cents"] == -1800
    september = read(api, f"/api/assets/{flat}/month", month="2026-09")
    assert september["planned_cents"] == 30000


def test_the_movements_name_each_total_and_find_it_by_that_name(
    mixed_year: TestClient,
) -> None:
    found = mixed_year.get("/api/movements", params={"text": "total de sheets"}).json()

    assert [m["display_name"] for m in found] == ["Total de Sheets"] * 2
