from collections.abc import Callable

import httpx2
from conftest import CAPTURE_TOKEN, CARD_PURCHASE, FakeAI
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]


def retire_hogar_while_the_ai_thinks(api: TestClient, ai: FakeAI) -> None:
    """The AI answers Hogar, which the owner retires into Otros while it thinks."""
    ids = {c["name"]: c["id"] for c in api.get("/api/categories").json()["categories"]}
    classify = ai.classify_expense

    def classify_then_retire(question):  # type: ignore[no-untyped-def]
        answer = classify(question)
        api.post(
            f"/api/categories/{ids['Hogar']}/retire", json={"merge_into": ids["Otros"]}
        )
        return answer

    ai.answer = "Hogar"
    ai.classify_expense = classify_then_retire  # type: ignore[method-assign]


def test_a_notice_is_not_lost_when_the_category_the_ai_chose_is_retired_meanwhile(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    retire_hogar_while_the_ai_thinks(api, ai)

    answer = capture(CARD_PURCHASE)

    assert answer.status_code == 200
    movement = api.get(f"/api/movements/{answer.json()['movement_id']}").json()
    assert movement["splits"][0]["category"] == "Otros"


def test_a_cash_expense_is_not_lost_when_the_category_the_ai_chose_is_retired_meanwhile(
    api: TestClient, ai: FakeAI
) -> None:
    retire_hogar_while_the_ai_thinks(api, ai)

    answer = api.post(
        "/api/capture/cash",
        json={"amount_cents": 350, "memo": "Café"},
        headers={"X-Api-Token": CAPTURE_TOKEN},
    )

    assert answer.status_code == 200
    movement = api.get(f"/api/movements/{answer.json()['movement_id']}").json()
    assert movement["splits"][0]["category"] == "Otros"
