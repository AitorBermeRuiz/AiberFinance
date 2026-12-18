from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_managing_expense_rules import add_rule, everything

TENANT = "Ana López G."
RENT: dict[str, Any] = {"kind": "income", "category": "Rentas", "asset": "Piso Ejemplo"}
PAYBACK: dict[str, Any] = {
    "kind": "refund",
    "amount_cents": 999,
    "refund_merchant": "PLATAFORMA EJEMPLO",
}
RENT_SENTENCE = "Todo pago de Ana López G. es Rentas de Piso Ejemplo"
PAYBACK_SENTENCE = (
    "Todo pago de 9,99 € de Ana López G. es el reembolso de tu último gasto en "
    "PLATAFORMA EJEMPLO"
)


def post(api: TestClient, **fields: Any) -> Any:
    return api.post("/api/rules", json={"match_text": TENANT} | fields)


def test_income_and_refund_rules_come_with_their_kind_and_sentence(
    api: TestClient,
) -> None:
    rent = add_rule(api, TENANT, **RENT)
    payback = add_rule(api, "ana lópez g.", **{**PAYBACK, "category": None})
    salary = add_rule(
        api,
        "EMPRESA EJEMPLO",
        "Nómina",
        kind="income",
        amount_cents=180000,
        display_name="La empresa",
    )
    expense = add_rule(api, "BAR EJEMPLO", "Ocio")

    assert api.get("/api/rules").json()["rules"] == [
        {
            "id": rent,
            "kind": "income",
            "match_text": TENANT,
            "amount_cents": None,
            "display_name": None,
            "category": "Rentas",
            "asset": "Piso Ejemplo",
            "refund_merchant": None,
            "frequency": None,
            "sentence": RENT_SENTENCE,
        },
        {
            "id": payback,
            "kind": "refund",
            "match_text": "ana lópez g.",
            "amount_cents": 999,
            "display_name": None,
            "category": None,
            "asset": None,
            "refund_merchant": "PLATAFORMA EJEMPLO",
            "frequency": None,
            "sentence": PAYBACK_SENTENCE.replace("Ana López G.", "ana lópez g."),
        },
        {
            "id": expense,
            "kind": "expense",
            "match_text": "BAR EJEMPLO",
            "amount_cents": None,
            "display_name": None,
            "category": "Ocio",
            "asset": None,
            "refund_merchant": None,
            "frequency": None,
            "sentence": "Todo gasto en BAR EJEMPLO es Ocio",
        },
        {
            "id": salary,
            "kind": "income",
            "match_text": "EMPRESA EJEMPLO",
            "amount_cents": 180000,
            "display_name": "La empresa",
            "category": "Nómina",
            "asset": None,
            "refund_merchant": None,
            "frequency": None,
            "sentence": "Todo pago de 1.800,00 € de La empresa es Nómina",
        },
    ]


def test_creating_an_income_rule_answers_it_in_a_sentence(api: TestClient) -> None:
    answer = post(api, **RENT)

    assert answer.status_code == 200
    told = answer.json()
    assert told["summary"] == f"Creada la regla «{RENT_SENTENCE}»."
    assert told["rule"]["sentence"] == RENT_SENTENCE
    assert told["confirmed"] == []


@pytest.mark.parametrize(
    ("existing", "new"),
    [(PAYBACK, RENT | {"amount_cents": 999}), (RENT | {"amount_cents": 999}, PAYBACK)],
)
def test_an_income_and_a_refund_rule_for_the_same_contact_and_amount_are_refused(
    api: TestClient, existing: dict[str, Any], new: dict[str, Any]
) -> None:
    post(api, **existing)
    before = everything(api)

    answer = post(api, **new, match_text="ANA LÓPEZ G.")

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "Ya hay una regla para «ANA LÓPEZ G.» con ese importe."
    }
    assert everything(api) == before


def test_the_same_contact_with_another_amount_or_none_is_another_rule(
    api: TestClient,
) -> None:
    post(api, **PAYBACK)

    assert post(api, **RENT).status_code == 200
    assert post(api, **RENT, amount_cents=65000).status_code == 200
    assert post(api, **PAYBACK | {"amount_cents": 1299}).status_code == 200
    # The same text as an expense rule is no collision: one reads the merchant.
    assert add_rule(api, TENANT, "Ocio")


@pytest.mark.parametrize(
    ("body", "detail"),
    [
        (
            RENT | {"category": "Ocio", "asset": None},
            "No hay ninguna categoría de ingreso «Ocio».",
        ),
        (RENT | {"asset": "Casa Ejemplo"}, "No hay ningún origen «Casa Ejemplo»."),
        (
            RENT | {"match_text": "  "},
            "Una regla de ingreso o de reembolso necesita el contacto que paga.",
        ),
        (
            {**PAYBACK, "amount_cents": None},
            "Una regla de reembolso necesita el importe exacto.",
        ),
        (
            {**PAYBACK, "refund_merchant": " "},
            "Una regla de reembolso necesita el comercio del gasto que devuelve.",
        ),
        (
            PAYBACK | {"category": "Ocio"},
            "Una regla de reembolso no lleva categoría ni origen: cuenta en su gasto.",
        ),
        (
            RENT | {"refund_merchant": "BAR"},
            "Solo una regla de reembolso lleva el comercio del gasto que devuelve.",
        ),
        (
            {"kind": "expense", "category": "Ocio", "asset": "Piso Ejemplo"},
            "Solo una regla de ingreso lleva origen.",
        ),
    ],
)
def test_an_income_or_refund_rule_missing_what_it_needs_is_refused(
    api: TestClient, body: dict[str, Any], detail: str
) -> None:
    before = everything(api)

    answer = post(api, **body)

    assert answer.status_code == 422
    assert answer.json() == {"detail": detail}
    assert everything(api) == before


def test_changing_an_income_rule_keeps_its_kind_and_what_it_does_not_name(
    api: TestClient,
) -> None:
    rule_id = post(api, **RENT).json()["rule"]["id"]

    answer = api.patch(f"/api/rules/{rule_id}", json={"amount_cents": 65000})

    assert answer.status_code == 200
    assert answer.json()["rule"] | {"id": 0} == {
        "id": 0,
        "kind": "income",
        "match_text": TENANT,
        "amount_cents": 65000,
        "display_name": None,
        "category": "Rentas",
        "asset": "Piso Ejemplo",
        "refund_merchant": None,
        "frequency": None,
        "sentence": "Todo pago de 650,00 € de Ana López G. es Rentas de Piso Ejemplo",
    }
    assert answer.json()["summary"].startswith("Cambiada la regla «Todo pago de 650")
    assert api.patch(f"/api/rules/{rule_id}", json={"kind": "refund"}).status_code == (
        422
    )


@pytest.mark.parametrize("rule", [RENT, PAYBACK])
def test_creating_changing_and_deleting_these_rules_can_be_undone(
    api: TestClient, rule: dict[str, Any]
) -> None:
    def undo(change: dict[str, Any]) -> None:
        assert api.post(f"/api/changes/{change['change_id']}/undo").status_code == 200

    undo(post(api, **rule).json())
    assert api.get("/api/rules").json() == {"rules": []}
    rule_id = post(api, **rule).json()["rule"]["id"]
    created = api.get("/api/rules").json()
    undo(api.patch(f"/api/rules/{rule_id}", json={"display_name": "Ana"}).json())
    assert api.get("/api/rules").json() == created
    undo(api.delete(f"/api/rules/{rule_id}").json())
    assert api.get("/api/rules").json() == created


def test_deleting_an_income_rule_says_its_sentence(api: TestClient) -> None:
    rule_id = post(api, **RENT).json()["rule"]["id"]

    answer = api.delete(f"/api/rules/{rule_id}")

    assert answer.status_code == 200
    assert answer.json()["summary"] == f"Borrada la regla «{RENT_SENTENCE}»."
