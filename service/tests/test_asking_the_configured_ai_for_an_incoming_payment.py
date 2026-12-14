"""The configured AI proposes an incoming payment, on a provider's API made up on this
machine: nothing here reaches a real one."""

import json

import test_asking_the_configured_ai_for_an_expense_category as configured
from fastapi.testclient import TestClient
from test_asking_the_ai_for_an_expense_category import Capture
from test_asking_the_configured_ai_for_an_expense_category import (
    FakeAnthropic,
    message,
)

# The service on the configured AI, and the made-up provider it calls.
api, anthropic = configured.api, configured.anthropic
CINEMA = (
    "Openbank info: pago con tu tarjeta **0000 el 03/11 18:05 por 41,13 EUR en "
    "CINES EJEMPLO ES."
)
BIZUM = "Has recibido un Bizum de 18,35  EUR de Ana López G. por peli tarjeta **0000"


def test_the_models_parts_become_the_proposal(
    api: TestClient, capture: Capture, anthropic: FakeAnthropic
) -> None:
    cinema = capture(CINEMA).json()["movement_id"]
    anthropic.reply = message(
        json.dumps({"refund": [{"expense": cinema, "amount_cents": 1835}]})
    )

    payment = capture(BIZUM).json()["movement_id"]

    found = api.get(f"/api/movements/{payment}").json()
    assert found["splits"] == [
        {"amount_cents": 1835, "kind": "refund", "category": None, "refund_of": cinema}
    ]
    assert found["proposal"]["basis"] == "ai"


def test_the_model_is_asked_with_the_refund_schema_and_no_card_digits(
    capture: Capture, anthropic: FakeAnthropic
) -> None:
    capture(CINEMA)
    anthropic.reply = message('{"refund": null}')

    capture(BIZUM)

    body = anthropic.requests[-1]["body"]
    assert body["output_config"]["format"]["schema"] == {
        "type": "object",
        "properties": {
            "refund": {
                "anyOf": [
                    {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "expense": {"type": "integer"},
                                "amount_cents": {"type": "integer"},
                            },
                            "required": ["expense", "amount_cents"],
                            "additionalProperties": False,
                        },
                    },
                    {"type": "null"},
                ]
            }
        },
        "required": ["refund"],
        "additionalProperties": False,
    }
    question = json.loads(body["messages"][0]["content"])
    assert question["amount_cents"] == 1835
    assert question["expenses"][0]["merchant"] == "CINES EJEMPLO ES"
    assert "0000" not in json.dumps(body)
