"""Movements: find anything that was recorded by month, account, category, status and
text, newest first, with the owner's display name where a rule gives one."""

from collections.abc import Callable
from typing import Any

import httpx2
from conftest import CARD_PURCHASE
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]


def enter(api: TestClient, **fields: object) -> int:
    entry = {"account": "CaixaBank", "amount_cents": -1000, "date": "2026-11-04"}
    answer = api.post("/api/movements", json=entry | fields)
    assert answer.status_code == 200, answer.text
    return int(answer.json()["id"])


def find(api: TestClient, **filters: str) -> list[int]:
    answer = api.get("/api/movements", params=filters)
    assert answer.status_code == 200, answer.text
    return [m["id"] for m in answer.json()]


def test_the_filters_narrow_the_list_to_exactly_what_matches_all_of_them(
    api: TestClient,
) -> None:
    wanted = enter(api, category="Suscripciones")
    enter(api, category="Ocio")  # another category
    enter(api, category="Suscripciones", account="Openbank")  # another account
    enter(api, category="Suscripciones", date="2026-10-30")  # another month
    enter(api, memo="Sin decidir")  # pending, in Otros

    found = find(
        api,
        month="2026-11",
        account="CaixaBank",
        category="Suscripciones",
        status="confirmed",
    )

    assert found == [wanted]


def test_the_newest_movement_comes_first(api: TestClient) -> None:
    older = enter(api, date="2026-11-02", category="Ocio")
    newer = enter(api, date="2026-11-04", category="Ocio")
    same_day_later = enter(api, date="2026-11-04", category="Ocio")

    assert find(api, month="2026-11") == [same_day_later, newer, older]


def test_a_pending_movement_is_found_by_its_status(api: TestClient) -> None:
    enter(api, category="Ocio")
    pending = enter(api, memo="Sin decidir")

    assert find(api, status="pending") == [pending]


def test_the_text_finds_the_display_name_though_the_bank_wrote_something_else(
    api: TestClient, capture: Capture
) -> None:
    api.post(
        "/api/rules",
        json={
            "kind": "expense",
            "match_text": "GYM EJEMPLO",
            "display_name": "Gimnasio Ejemplo",
            "category": "Ocio",
        },
    )
    gym = int(
        capture(
            CARD_PURCHASE.replace("SUPERMERCADO EJEMPLO ES", "RECIBO GYM EJEMPLO SL")
        ).json()["movement_id"]
    )
    enter(api, memo="Otra cosa", category="Ocio")

    assert find(api, text="gimnasio") == [gym]
    assert find(api, text="recibo gym") == [gym]


def test_the_text_finds_a_memo_and_a_contact(api: TestClient) -> None:
    lunch = enter(api, memo="Comida con Ana", category="Ocio")
    enter(api, memo="Otra cosa", category="Ocio")

    assert find(api, text="ana") == [lunch]


def test_a_movement_shows_the_display_name_its_rule_gives(
    api: TestClient, capture: Capture
) -> None:
    api.post(
        "/api/rules",
        json={
            "kind": "expense",
            "match_text": "GYM EJEMPLO",
            "display_name": "Gimnasio Ejemplo",
            "category": "Ocio",
        },
    )
    gym = capture(
        CARD_PURCHASE.replace("SUPERMERCADO EJEMPLO ES", "RECIBO GYM EJEMPLO SL")
    ).json()["movement_id"]
    shop = capture(CARD_PURCHASE).json()["movement_id"]

    by_id: dict[int, Any] = {m["id"]: m for m in api.get("/api/movements").json()}
    pending: dict[int, Any] = {
        m["id"]: m for m in api.get("/api/inbox").json()["movements"]
    }

    assert by_id[gym]["display_name"] == "Gimnasio Ejemplo"
    assert by_id[gym]["merchant"] == "RECIBO GYM EJEMPLO SL"
    assert by_id[shop]["display_name"] is None
    assert pending[shop]["display_name"] is None


def test_an_expected_payment_is_not_a_movement(api: TestClient) -> None:
    api.post(
        "/api/recurring",
        json={
            "match_text": "GIMNASIO EJEMPLO",
            "display_name": "Gimnasio",
            "amount_cents": 3500,
            "frequency": "monthly",
            "day": 10,
            "category": "Ocio",
            "account": "Openbank",
        },
    )

    assert find(api) == []


def test_a_transfer_is_listed_once_unless_an_account_is_asked_for(
    api: TestClient,
) -> None:
    moved = enter(api, memo="Traspaso a Openbank")
    answer = api.put(f"/api/movements/{moved}/transfer", json={"account": "Openbank"})
    assert answer.status_code == 200, answer.text

    assert len(find(api)) == 1
    assert len(find(api, account="Openbank")) == 1
    assert len(find(api, account="CaixaBank")) == 1
