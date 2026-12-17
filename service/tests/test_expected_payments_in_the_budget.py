"""The budget shows what is still to go out apart from what was spent, and the surplus."""

from pathlib import Path
from typing import Any

import pytest
from conftest import Capture, add, mark, purchase
from fastapi.testclient import TestClient


@pytest.fixture
def startup_data(flat_startup_data: Path) -> Path:
    return flat_startup_data


def budget(api: TestClient, month: str = "2026-11") -> dict[str, Any]:
    answer = api.get("/api/budget", params={"month": month})
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body


def row(api: TestClient, category: str) -> dict[str, Any]:
    [found] = [c for c in budget(api)["categories"] if c["category"] == category]
    return dict(found)


def test_an_expected_payment_shows_beside_spent_and_is_not_spent(
    api: TestClient,
) -> None:
    before = budget(api)
    add(api, amount_cents=31826, category="Ocio", day=28)

    after = budget(api)
    ocio = row(api, "Ocio")
    assert ocio["expected_cents"] == 31826
    assert ocio["spent_cents"] == next(
        c["spent_cents"] for c in before["categories"] if c["category"] == "Ocio"
    )
    assert after["personal"]["spent_cents"] == before["personal"]["spent_cents"]
    assert after["personal"]["expected_cents"] == 31826


def test_the_surplus_is_the_budget_less_spent_and_expected(api: TestClient) -> None:
    add(api, amount_cents=17540, category="Ocio", day=28)

    personal = budget(api)["personal"]
    assert personal["surplus_cents"] == (
        personal["budget_cents"] - personal["spent_cents"] - 17540
    )
    assert personal["total_with_expected_cents"] == personal["spent_cents"] + 17540


def test_when_expected_passes_the_budget_there_is_no_surplus(api: TestClient) -> None:
    add(api, amount_cents=9_999_900, category="Ocio", day=28)

    personal = budget(api)["personal"]
    assert personal["total_with_expected_cents"] > personal["budget_cents"]
    assert personal["surplus_cents"] is None
    assert (
        personal["expected_overage_cents"]
        == personal["total_with_expected_cents"] - personal["budget_cents"]
    )


def test_spent_alone_over_the_budget_is_not_an_overage_by_what_is_expected(
    api: TestClient, capture: Capture
) -> None:
    purchase(capture, "03/11", "TIENDA EJEMPLO ES", "99999,00")
    add(api, amount_cents=1000, category="Ocio", day=28)

    personal = budget(api)["personal"]
    assert personal["spent_cents"] > personal["budget_cents"]
    assert personal["surplus_cents"] is None
    assert personal["expected_overage_cents"] is None


def test_a_category_says_when_its_expected_payments_take_it_past_its_cap(
    api: TestClient,
) -> None:
    add(api, amount_cents=9_999_900, category="Ocio", day=28)

    assert row(api, "Ocio")["expected_passes_cap"] is True
    assert row(api, "Alimentación")["expected_passes_cap"] is False


def test_an_expected_payment_of_the_flat_changes_nothing_here(api: TestClient) -> None:
    before = budget(api)
    add(api, amount_cents=60000, category="Piso", match_text="ALQUILER", day=1)

    assert budget(api) == before
    assert before["personal"]["expected_cents"] == 0


def test_once_the_charge_arrives_the_expected_stretch_is_spent(
    api: TestClient, capture: Capture
) -> None:
    movement_id = purchase(capture, "03/11", "SUSCRIPCION EJEMPLO ES", "12,47")
    mark(api, movement_id)
    assert row(api, "Otros")["expected_cents"] == 0  # it arrived this month

    next_month = {c["category"]: c for c in budget(api, "2026-12")["categories"]}
    assert next_month["Otros"]["expected_cents"] == 1247
