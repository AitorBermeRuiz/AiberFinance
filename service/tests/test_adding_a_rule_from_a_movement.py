from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from conftest import CAPTURE_TOKEN, CARD_PURCHASE, CARD_REFUND
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]
MERCHANT = "SUPERMERCADO EJEMPLO ES"


def at(merchant: str, amount: str = "12,40") -> str:
    """A card purchase notice at this merchant."""
    return CARD_PURCHASE.replace(MERCHANT, merchant).replace("12,40", amount)


def suggestion(
    api: TestClient, movement_id: int, category: str | None = None
) -> dict[str, Any]:
    params = {} if category is None else {"category": category}
    answer = api.get(f"/api/movements/{movement_id}/rule-suggestion", params=params)
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body


def create_suggested(api: TestClient, movement_id: int, category: str) -> Any:
    """Create the rule the movement suggests, as the Inbox does; the answer's body."""
    suggested = suggestion(api, movement_id, category)
    answer = api.post(
        "/api/rules",
        json={"match_text": suggested["match_text"], "category": category},
    )
    assert answer.status_code == 200, answer.text
    return answer.json()


def classified(api: TestClient, movement_id: int) -> tuple[str, str]:
    movement = api.get(f"/api/movements/{movement_id}").json()
    return movement["status"], movement["splits"][0]["category"]


def test_a_pending_expense_suggests_its_cleaned_merchant_and_the_rule_as_a_sentence(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    assert suggestion(api, movement_id) == {
        "match_text": "SUPERMERCADO EJEMPLO",
        "category": "Otros",
        "sentence": "Todo gasto en SUPERMERCADO EJEMPLO es Otros",
    }


def test_the_suggestion_takes_the_category_the_owner_chooses(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    assert suggestion(api, movement_id, "Alimentación") == {
        "match_text": "SUPERMERCADO EJEMPLO",
        "category": "Alimentación",
        "sentence": "Todo gasto en SUPERMERCADO EJEMPLO es Alimentación",
    }


# Made-up merchant texts in the shapes a bank writes them, each with another charge at
# the same merchant whose text varies: the suggested text is in both.
@pytest.mark.parametrize(
    ("merchant", "cleaned", "another_charge"),
    [
        (
            "MODA EJEMPLO CIUDAD EJEMPLO ES",
            "MODA EJEMPLO",
            "MODA EJEMPLO OTRA CIUDAD ES",
        ),
        (
            "MUSICAEJEMPLO P00A0AAA00 Ciudad SE",
            "MUSICAEJEMPLO",
            "MUSICAEJEMPLO P11B1BBB11 Ciudad SE",
        ),
        (
            "WWW.TIENDA-EJEMPLO +10000000000 LU",
            "WWW.TIENDA-EJEMPLO",
            "WWW.TIENDA-EJEMPLO ejemplo.com/bill LU",
        ),
        (
            "NUBE *EJEMPLO 0AB0CD CIUDAD IE",
            "NUBE *EJEMPLO",
            "NUBE *EJEMPLO 1EF1GH CIUDAD IE",
        ),
        ("Bar Ejemplo ES", "Bar Ejemplo", "BAR EJEMPLO ES"),
        (
            "PANADERIA LA ESPIGA CIUDAD ES",
            "PANADERIA LA ESPIGA",
            "PANADERIA LA ESPIGA OTRA CIUDAD ES",
        ),
        ("FARMACIA ES", "FARMACIA", "FARMACIA CENTRAL ES"),
    ],
)
def test_the_suggested_text_leaves_out_what_varies_between_charges(
    api: TestClient, capture: Capture, merchant: str, cleaned: str, another_charge: str
) -> None:
    first = capture(at(merchant)).json()["movement_id"]
    later = capture(at(another_charge, "5,00")).json()["movement_id"]

    assert suggestion(api, first)["match_text"] == cleaned
    created = create_suggested(api, first, "Ocio")
    assert [m["id"] for m in created["confirmed"]] == [first, later]


def test_creating_the_suggested_rule_confirms_that_expense_and_the_pending_it_matches(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    same_merchant = capture(at("SUPERMERCADO EJEMPLO CIUDAD ES", "35,00")).json()[
        "movement_id"
    ]
    other = capture(at("BAR EJEMPLO ES")).json()["movement_id"]

    created = create_suggested(api, movement_id, "Alimentación")

    assert created["rule"]["sentence"] == (
        "Todo gasto en SUPERMERCADO EJEMPLO es Alimentación"
    )
    assert [m["id"] for m in created["confirmed"]] == [movement_id, same_merchant]
    assert classified(api, movement_id) == ("confirmed", "Alimentación")
    assert classified(api, same_merchant) == ("confirmed", "Alimentación")
    assert [m["id"] for m in api.get("/api/inbox").json()["movements"]] == [other]


def test_creating_a_rule_from_an_expense_can_be_undone(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    same_merchant = capture(at(MERCHANT, "35,00")).json()["movement_id"]
    created = create_suggested(api, movement_id, "Alimentación")

    answer = api.post(f"/api/changes/{created['change_id']}/undo")

    assert answer.status_code == 200, answer.text
    assert classified(api, movement_id) == ("pending", "Otros")
    assert classified(api, same_merchant) == ("pending", "Otros")
    assert api.get("/api/rules").json() == {"rules": []}


def test_an_expense_without_the_banks_text_suggests_no_rule(
    api: TestClient,
) -> None:
    cash = api.post(
        "/api/capture/cash",
        json={"amount_cents": 350, "memo": "Mercado"},
        headers={"X-Api-Token": CAPTURE_TOKEN},
    ).json()["movement_id"]

    answer = api.get(f"/api/movements/{cash}/rule-suggestion")

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "Solo un gasto con el texto del banco admite una regla."
    }


def test_money_in_with_the_banks_text_suggests_no_rule(
    api: TestClient, capture: Capture
) -> None:
    refund = capture(CARD_REFUND).json()["movement_id"]

    answer = api.get(f"/api/movements/{refund}/rule-suggestion")

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "Solo un gasto con el texto del banco admite una regla."
    }


@pytest.mark.parametrize("category", ["Inventada", "Nómina"])
def test_a_suggestion_for_a_category_that_is_not_an_expense_one_is_refused(
    api: TestClient, capture: Capture, category: str
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    answer = api.get(
        f"/api/movements/{movement_id}/rule-suggestion", params={"category": category}
    )

    assert answer.status_code == 422
    assert answer.json() == {
        "detail": f"No hay ninguna categoría de gasto «{category}»."
    }


def test_a_missing_movement_suggests_no_rule(api: TestClient) -> None:
    answer = api.get("/api/movements/999/rule-suggestion")

    assert answer.status_code == 404
    assert answer.json() == {"detail": "Ese movimiento no existe."}


def test_correcting_an_expense_a_rule_confirmed_changes_only_that_expense(
    api: TestClient, capture: Capture
) -> None:
    corrected = capture(CARD_PURCHASE).json()["movement_id"]
    create_suggested(api, corrected, "Alimentación")  # confirms it by the rule
    rules = api.get("/api/rules").json()
    other = capture(at(MERCHANT, "35,00")).json()["movement_id"]

    answer = api.put(f"/api/movements/{corrected}/splits", json={"category": "Hogar"})

    assert answer.status_code == 200, answer.text
    assert classified(api, corrected) == ("confirmed", "Hogar")
    assert classified(api, other) == ("confirmed", "Alimentación")
    assert api.get("/api/rules").json() == rules
    # The rule still classifies the next charge.
    later = capture(at(MERCHANT, "5,00")).json()["movement_id"]
    assert classified(api, later) == ("confirmed", "Alimentación")


def test_an_exception_can_be_undone(api: TestClient, capture: Capture) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    create_suggested(api, movement_id, "Alimentación")
    corrected = api.put(
        f"/api/movements/{movement_id}/splits", json={"category": "Hogar"}
    ).json()

    answer = api.post(f"/api/changes/{corrected['change_id']}/undo")

    assert answer.status_code == 200, answer.text
    assert classified(api, movement_id) == ("confirmed", "Alimentación")
