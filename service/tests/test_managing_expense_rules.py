from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from conftest import CARD_PURCHASE
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]
MERCHANT = "SUPERMERCADO EJEMPLO ES"
FIRST_TIME = {
    "basis": "fallback",
    "reason": "No se parece a nada confirmado: va a Otros.",
    "alternative": None,
}
SENTENCE = "Todo gasto en Supermercado Ejemplo es Alimentación"


def at(merchant: str, amount: str = "12,40") -> str:
    """A card purchase notice at this merchant."""
    return CARD_PURCHASE.replace(MERCHANT, merchant).replace("12,40", amount)


def add_rule(api: TestClient, match_text: str, category: str, **fields: Any) -> int:
    answer = api.post(
        "/api/rules", json={"match_text": match_text, "category": category} | fields
    )
    assert answer.status_code == 200, answer.text
    rule_id: int = answer.json()["rule"]["id"]
    return rule_id


def movement(api: TestClient, movement_id: int) -> dict[str, Any]:
    """As a list of movements gives it: without what only the detail adds."""
    answer: dict[str, Any] = api.get(f"/api/movements/{movement_id}").json()
    return {k: v for k, v in answer.items() if k not in ("statement_line", "refunds")}


def classified(api: TestClient, movement_id: int) -> tuple[str, str, dict[str, str]]:
    """A movement's status, category and proposal."""
    found = movement(api, movement_id)
    return found["status"], found["splits"][0]["category"], found["proposal"]


def inbox_ids(api: TestClient) -> list[int]:
    return [m["id"] for m in api.get("/api/inbox").json()["movements"]]


def everything(api: TestClient) -> tuple[Any, ...]:
    """What a refusal must leave as it was: rules, inbox and changes."""
    return tuple(
        api.get(f"/api/{path}").json() for path in ("rules", "inbox", "changes")
    )


def test_the_rules_come_by_name_each_with_its_sentence(api: TestClient) -> None:
    supermercado = add_rule(
        api,
        "SUPERMERCADO EJEMPLO",
        "Alimentación",
        display_name="Supermercado Ejemplo",
    )
    bar = add_rule(api, "BAR EJEMPLO", "Ocio", amount_cents=250)

    assert api.get("/api/rules").json() == {
        "rules": [
            {
                "id": bar,
                "kind": "expense",
                "match_text": "BAR EJEMPLO",
                "amount_cents": 250,
                "display_name": None,
                "category": "Ocio",
                "asset": None,
                "refund_merchant": None,
                "frequency": None,
                "sentence": "Todo gasto de 2,50 € en BAR EJEMPLO es Ocio",
            },
            {
                "id": supermercado,
                "kind": "expense",
                "match_text": "SUPERMERCADO EJEMPLO",
                "amount_cents": None,
                "display_name": "Supermercado Ejemplo",
                "category": "Alimentación",
                "asset": None,
                "refund_merchant": None,
                "frequency": None,
                "sentence": SENTENCE,
            },
        ]
    }


def test_creating_a_rule_confirms_the_pending_expenses_it_matches_and_answers_them(
    api: TestClient, capture: Capture
) -> None:
    matching = capture(CARD_PURCHASE).json()["movement_id"]
    other = capture(at("BAR EJEMPLO ES")).json()["movement_id"]
    corrected = capture(at(MERCHANT, "35,00")).json()["movement_id"]
    api.put(f"/api/movements/{corrected}/splits", json={"category": "Hogar"})
    corrected_before = movement(api, corrected)

    answer = api.post(
        "/api/rules",
        json={
            "match_text": "  Supermercado   Ejemplo ",
            "display_name": "Supermercado Ejemplo",
            "category": "Alimentación",
        },
    )

    assert answer.status_code == 200
    told = answer.json()
    assert told == {
        "change_id": told["change_id"],
        "summary": f"Creada la regla «{SENTENCE}».",
        "rule": {
            "id": told["rule"]["id"],
            "kind": "expense",
            "match_text": "Supermercado Ejemplo",
            "amount_cents": None,
            "display_name": "Supermercado Ejemplo",
            "category": "Alimentación",
            "asset": None,
            "refund_merchant": None,
            "frequency": None,
            "sentence": SENTENCE,
        },
        "confirmed": [movement(api, matching)],
    }
    assert classified(api, matching) == (
        "confirmed",
        "Alimentación",
        {
            "basis": "rule",
            "reason": "Una regla tuya lo pone en Alimentación.",
            "alternative": None,
        },
    )
    # confirmed: never touched, but for the name its new rule gives it
    assert movement(api, corrected) == corrected_before | {
        "display_name": "Supermercado Ejemplo"
    }
    assert inbox_ids(api) == [other]
    assert api.get("/api/changes").json()["changes"][0]["summary"] == told["summary"]


def test_a_pending_expense_two_rules_match_goes_where_the_most_specific_says(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]
    deleted = api.delete(f"/api/movements/{movement_id}").json()["change_id"]
    add_rule(api, "SUPERMERCADO", "Ocio", amount_cents=1240)
    api.post(f"/api/changes/{deleted}/undo")  # back, pending, with the rule there

    add_rule(api, "SUPERMERCADO EJEMPLO", "Hogar")

    assert classified(api, movement_id)[:2] == ("confirmed", "Ocio")


def test_changing_a_rule_confirms_the_pending_expenses_it_now_matches(
    api: TestClient, capture: Capture
) -> None:
    rule_id = add_rule(api, "BAR EJEMPLO", "Ocio", amount_cents=500)
    pending = capture(at("BAR EJEMPLO ES")).json()["movement_id"]  # 12,40, not 5,00

    answer = api.patch(
        f"/api/rules/{rule_id}",
        json={"amount_cents": None, "display_name": "Bar Ejemplo", "category": "Hogar"},
    )

    assert answer.status_code == 200
    told = answer.json()
    assert told == {
        "change_id": told["change_id"],
        "summary": "Cambiada la regla «Todo gasto en Bar Ejemplo es Hogar».",
        "rule": {
            "id": rule_id,
            "kind": "expense",
            "match_text": "BAR EJEMPLO",
            "amount_cents": None,
            "display_name": "Bar Ejemplo",
            "category": "Hogar",
            "asset": None,
            "refund_merchant": None,
            "frequency": None,
            "sentence": "Todo gasto en Bar Ejemplo es Hogar",
        },
        "confirmed": [movement(api, pending)],
    }
    assert classified(api, pending)[:2] == ("confirmed", "Hogar")
    assert api.get("/api/rules").json() == {"rules": [told["rule"]]}


def test_changing_a_rule_keeps_what_the_change_does_not_name(
    api: TestClient, capture: Capture
) -> None:
    rule_id = add_rule(
        api, "BAR EJEMPLO", "Ocio", amount_cents=1240, display_name="Bar Ejemplo"
    )
    pending = capture(CARD_PURCHASE).json()["movement_id"]

    answer = api.patch(
        f"/api/rules/{rule_id}",
        json={"match_text": "supermercado", "display_name": None},
    )

    assert answer.status_code == 200
    assert answer.json()["rule"] == {
        "id": rule_id,
        "kind": "expense",
        "match_text": "supermercado",
        "amount_cents": 1240,
        "display_name": None,
        "category": "Ocio",
        "asset": None,
        "refund_merchant": None,
        "frequency": None,
        "sentence": "Todo gasto de 12,40 € en supermercado es Ocio",
    }
    assert [m["id"] for m in answer.json()["confirmed"]] == [pending]


def test_a_rule_never_loses_its_text_or_its_category(api: TestClient) -> None:
    rule_id = add_rule(api, "BAR EJEMPLO", "Ocio")
    before = everything(api)

    answers = [
        api.patch(f"/api/rules/{rule_id}", json={field: None})
        for field in ("match_text", "category")
    ]

    for answer in answers:
        assert answer.status_code == 422
        assert answer.json() == {"detail": "Petición no válida en: body."}
    assert everything(api) == before


def test_deleting_a_rule_leaves_its_movements_as_they_are(
    api: TestClient, capture: Capture
) -> None:
    rule_id = add_rule(api, "SUPERMERCADO", "Alimentación")
    ruled = capture(CARD_PURCHASE).json()["movement_id"]
    ruled_before = movement(api, ruled)

    answer = api.delete(f"/api/rules/{rule_id}")

    assert answer.status_code == 200
    assert answer.json() == {
        "change_id": answer.json()["change_id"],
        "summary": "Borrada la regla «Todo gasto en SUPERMERCADO es Alimentación».",
    }
    assert movement(api, ruled) == ruled_before
    assert api.get("/api/rules").json() == {"rules": []}
    # No longer ruled: memory proposes what the rule had confirmed.
    later = capture(at(MERCHANT, "35,00")).json()["movement_id"]
    assert classified(api, later)[:2] == ("pending", "Alimentación")


@pytest.mark.parametrize("method", ["PATCH", "DELETE"])
def test_a_rule_that_does_not_exist_is_refused(api: TestClient, method: str) -> None:
    add_rule(api, "BAR EJEMPLO", "Ocio")
    before = everything(api)

    answer = api.request(
        method,
        "/api/rules/99",
        json={"category": "Hogar"} if method == "PATCH" else None,
    )

    assert answer.status_code == 404
    assert answer.json() == {"detail": "Esa regla no existe."}
    assert everything(api) == before


@pytest.mark.parametrize(
    ("amount", "detail"),
    [
        (None, "Ya hay una regla para «supermercado ejemplo» sin importe."),
        (1240, "Ya hay una regla para «supermercado ejemplo» con ese importe."),
    ],
)
def test_a_rule_with_the_same_text_and_amount_as_another_is_refused(
    api: TestClient, capture: Capture, amount: int | None, detail: str
) -> None:
    add_rule(api, "SUPERMERCADO EJEMPLO", "Alimentación", amount_cents=amount)
    capture(at(MERCHANT, "35,00"))
    before = everything(api)

    answer = api.post(
        "/api/rules",
        json={
            "match_text": "supermercado ejemplo",
            "category": "Hogar",
            "amount_cents": amount,
        },
    )

    assert answer.status_code == 409
    assert answer.json() == {"detail": detail}
    assert everything(api) == before


def test_the_same_text_with_another_amount_is_another_rule(api: TestClient) -> None:
    add_rule(api, "SUPERMERCADO EJEMPLO", "Alimentación")

    add_rule(api, "supermercado ejemplo", "Hogar", amount_cents=1240)

    assert len(api.get("/api/rules").json()["rules"]) == 2


def test_changing_a_rule_into_another_one_is_refused(api: TestClient) -> None:
    add_rule(api, "BAR EJEMPLO", "Ocio")
    rule_id = add_rule(api, "SUPERMERCADO", "Alimentación")
    before = everything(api)

    answer = api.patch(f"/api/rules/{rule_id}", json={"match_text": "bar ejemplo"})

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "Ya hay una regla para «bar ejemplo» sin importe."
    }
    assert everything(api) == before
    # Its own text is no collision.
    same = api.patch(f"/api/rules/{rule_id}", json={"match_text": "SUPERMERCADO"})
    assert same.status_code == 200


@pytest.mark.parametrize(
    ("body", "detail"),
    [
        (
            {"match_text": "BAR", "category": "Nómina"},  # an income category
            "No hay ninguna categoría de gasto «Nómina».",
        ),
        (
            {"match_text": "BAR", "category": "Viajes"},
            "No hay ninguna categoría de gasto «Viajes».",
        ),
        (
            {"match_text": "   ", "category": "Ocio"},
            "Una regla necesita el texto que busca en el comercio.",
        ),
    ],
)
def test_a_rule_without_an_expense_category_or_a_text_is_refused(
    api: TestClient, body: dict[str, str], detail: str
) -> None:
    rule_id = add_rule(api, "SUPERMERCADO", "Alimentación")
    before = everything(api)

    answers = [
        api.post("/api/rules", json=body),
        api.patch(f"/api/rules/{rule_id}", json=body),
    ]

    for answer in answers:
        assert answer.status_code == 422
        assert answer.json() == {"detail": detail}
    assert everything(api) == before


def test_undoing_a_new_rule_puts_back_the_movements_it_confirmed(
    api: TestClient, capture: Capture
) -> None:
    pending = capture(CARD_PURCHASE).json()["movement_id"]
    before = movement(api, pending)
    change_id = api.post(
        "/api/rules", json={"match_text": "SUPERMERCADO", "category": "Alimentación"}
    ).json()["change_id"]

    answer = api.post(f"/api/changes/{change_id}/undo")

    assert answer.status_code == 200
    assert answer.json()["summary"] == (
        "Deshecho: Creada la regla «Todo gasto en SUPERMERCADO es Alimentación»."
    )
    assert api.get("/api/rules").json() == {"rules": []}
    assert movement(api, pending) == before
    assert before["proposal"] == FIRST_TIME


def test_undoing_a_change_to_a_rule_puts_back_the_rule_and_its_movements(
    api: TestClient, capture: Capture
) -> None:
    rule_id = add_rule(api, "BAR EJEMPLO", "Ocio")
    rules_before = api.get("/api/rules").json()
    pending = capture(CARD_PURCHASE).json()["movement_id"]
    before = movement(api, pending)
    change_id = api.patch(
        f"/api/rules/{rule_id}", json={"match_text": "SUPERMERCADO"}
    ).json()["change_id"]

    answer = api.post(f"/api/changes/{change_id}/undo")

    assert answer.status_code == 200
    assert api.get("/api/rules").json() == rules_before
    assert movement(api, pending) == before


def test_undoing_a_deleted_rule_puts_it_back(api: TestClient, capture: Capture) -> None:
    rule_id = add_rule(api, "SUPERMERCADO", "Alimentación")
    rules_before = api.get("/api/rules").json()
    ruled = capture(CARD_PURCHASE).json()["movement_id"]
    change_id = api.delete(f"/api/rules/{rule_id}").json()["change_id"]

    answer = api.post(f"/api/changes/{change_id}/undo")

    assert answer.status_code == 200
    assert api.get("/api/rules").json() == rules_before
    assert classified(api, ruled)[0] == "confirmed"
    later = capture(at(MERCHANT, "35,00")).json()["movement_id"]
    assert classified(api, later)[0] == "confirmed"


def test_undo_is_refused_when_it_would_leave_two_equal_rules(api: TestClient) -> None:
    rule_id = add_rule(api, "BAR EJEMPLO", "Ocio")
    change_id = api.patch(
        f"/api/rules/{rule_id}", json={"match_text": "BAR OTRO"}
    ).json()["change_id"]
    add_rule(api, "bar ejemplo", "Hogar")
    before = everything(api)

    answer = api.post(f"/api/changes/{change_id}/undo")

    assert answer.status_code == 409
    assert answer.json() == {"detail": "No se puede deshacer: ya hay otra regla igual."}
    assert everything(api) == before


def test_undo_is_refused_when_the_rule_changed_afterwards(api: TestClient) -> None:
    created = api.post(
        "/api/rules", json={"match_text": "BAR EJEMPLO", "category": "Ocio"}
    ).json()
    api.patch(f"/api/rules/{created['rule']['id']}", json={"category": "Hogar"})
    before = everything(api)

    answer = api.post(f"/api/changes/{created['change_id']}/undo")

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "No se puede deshacer: la regla ha cambiado después de ese cambio."
    }
    assert everything(api) == before


def test_undoing_a_delete_puts_back_a_movement_whose_rule_is_gone(
    api: TestClient, capture: Capture
) -> None:
    rule_id = add_rule(api, "SUPERMERCADO", "Alimentación")
    ruled = capture(CARD_PURCHASE).json()["movement_id"]
    before = movement(api, ruled)
    deleted = api.delete(f"/api/movements/{ruled}").json()["change_id"]
    api.delete(f"/api/rules/{rule_id}")

    answer = api.post(f"/api/changes/{deleted}/undo")

    assert answer.status_code == 200
    assert movement(api, ruled) == before
