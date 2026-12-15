from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from conftest import CAPTURE_TOKEN, CARD_PURCHASE
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]
MERCHANT = "SUPERMERCADO EJEMPLO ES"
FIRST_TIME = {
    "basis": "fallback",
    "reason": "No se parece a nada confirmado: va a Otros.",
    "alternative": None,
}


def ruled(category: str) -> dict[str, Any]:
    return {
        "basis": "rule",
        "reason": f"Una regla tuya lo pone en {category}.",
        "alternative": None,
    }


def at(merchant: str, amount: str = "12,40") -> str:
    """A card purchase notice at this merchant."""
    return CARD_PURCHASE.replace(MERCHANT, merchant).replace("12,40", amount)


def add_rule(api: TestClient, match_text: str, category: str, **fields: Any) -> None:
    answer = api.post(
        "/api/rules", json={"match_text": match_text, "category": category} | fields
    )
    assert answer.status_code == 200, answer.text


def classified(api: TestClient, movement_id: int) -> tuple[str, str, dict[str, Any]]:
    """A movement's status, category and proposal."""
    movement = api.get(f"/api/movements/{movement_id}").json()
    return movement["status"], movement["splits"][0]["category"], movement["proposal"]


def test_a_captured_expense_matching_a_rule_is_born_confirmed_in_its_category(
    api: TestClient, capture: Capture
) -> None:
    add_rule(api, "supermercado ejemplo", "Alimentación")  # in any case

    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    assert classified(api, movement_id) == (
        "confirmed",
        "Alimentación",
        ruled("Alimentación"),
    )
    assert api.get("/api/inbox").json() == {"count": 0, "movements": [], "same_as": []}


def test_a_rule_comes_before_memory(api: TestClient, capture: Capture) -> None:
    first = capture(CARD_PURCHASE).json()["movement_id"]
    api.put(f"/api/movements/{first}/splits", json={"category": "Hogar"})
    add_rule(api, "SUPERMERCADO", "Alimentación")

    second = capture(at(MERCHANT, "35,00")).json()["movement_id"]

    assert classified(api, second) == (
        "confirmed",
        "Alimentación",
        ruled("Alimentación"),
    )


# Each pair in both orders: which rule was created first decides nothing.
@pytest.mark.parametrize(
    "rules",
    [
        # One with an amount beats a longer text without one.
        [("SUPERMERCADO EJEMPLO", None, "Hogar"), ("SUPERMERCADO", 1240, "Ocio")],
        [("SUPERMERCADO", 1240, "Ocio"), ("SUPERMERCADO EJEMPLO", None, "Hogar")],
        # Then the longer text.
        [("SUPERMERCADO", None, "Hogar"), ("SUPERMERCADO EJEMPLO", None, "Ocio")],
        [("SUPERMERCADO EJEMPLO", None, "Ocio"), ("SUPERMERCADO", None, "Hogar")],
    ],
)
def test_the_most_specific_rule_wins(
    api: TestClient, capture: Capture, rules: list[tuple[str, int | None, str]]
) -> None:
    for match_text, amount, category in rules:
        add_rule(api, match_text, category, amount_cents=amount)

    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    assert classified(api, movement_id) == ("confirmed", "Ocio", ruled("Ocio"))


def test_a_rule_with_an_amount_does_not_apply_to_another_amount(
    api: TestClient, capture: Capture
) -> None:
    add_rule(api, "SUPERMERCADO", "Alimentación", amount_cents=1240)

    movement_id = capture(at(MERCHANT, "35,00")).json()["movement_id"]

    assert classified(api, movement_id) == ("pending", "Otros", FIRST_TIME)


def test_a_rule_does_not_apply_to_what_the_owner_typed(api: TestClient) -> None:
    add_rule(api, "Mercado", "Alimentación")

    by_hand = api.post(
        "/api/movements",
        json={
            "account": "Efectivo",
            "amount_cents": -1240,
            "date": "2026-11-04",
            "memo": "Mercado central",
        },
    ).json()["id"]
    cash = api.post(
        "/api/capture/cash",
        json={"amount_cents": 350, "memo": "Mercado"},
        headers={"X-Api-Token": CAPTURE_TOKEN},
    ).json()["movement_id"]

    assert classified(api, by_hand) == ("pending", "Otros", FIRST_TIME)
    assert classified(api, cash) == ("pending", "Otros", FIRST_TIME)
