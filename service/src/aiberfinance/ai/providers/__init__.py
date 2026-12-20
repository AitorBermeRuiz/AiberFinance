"""The external AI on a model provider's API, chosen by configuration. The question, its
schema and the reading of the answer are written here once; each provider only sends a
question with its JSON schema and returns the JSON text its model wrote."""

import dataclasses
import json
import logging
import os
from typing import Any, Protocol

from aiberfinance.ai.port import (
    AI,
    ExpenseQuestion,
    RefundQuestion,
    TemplateProposal,
    TemplateQuestion,
)
from aiberfinance.ai.providers.anthropic import AnthropicProvider

INSTRUCTIONS = (
    "You classify one expense of a person who lives in Spain. Answer the category "
    "whose description fits it best, or null when the data is not enough to tell."
)
REFUND_INSTRUCTIONS = (
    "A person who lives in Spain received this payment; the expenses are theirs from "
    "the 30 days before it. Answer which expenses it pays back and how many cents of "
    "each, following any amounts written in the memo, never more than an expense's "
    "remaining_cents nor, in all, more than the payment. Answer an empty list when it "
    "is not a refund, or null when the data is not enough to tell."
)
TEMPLATE_INSTRUCTIONS = (
    "These are the first rows of a bank statement file (a table of a bank in Spain; long "
    "numbers are masked as ####). Describe how it is laid out. Answer the bank's name "
    "and, for each of booking_date, text and amount, and when the file has them "
    "value_date, more_text and balance, the exact text of that column's header cell. "
    "Answer date_format as Python strptime writes the dates of the lines, decimal_mark "
    "as the mark the amounts use, and newest_first true when the lines run from the "
    "newest to the oldest. Answer null when this is not a statement."
)
# Each provider's name in AIBERFINANCE_AI_PROVIDER: its key's variable and its adapter.
PROVIDERS = {"anthropic": ("AIBERFINANCE_ANTHROPIC_API_KEY", AnthropicProvider)}

_log = logging.getLogger(__name__)


class Provider(Protocol):
    def answer(self, instructions: str, content: str, schema: dict[str, Any]) -> str:
        """The JSON text the model wrote. Raises on any failure, and AIUnavailable when
        the model did not finish normally."""
        ...


class ModelAI:
    """The AI port on a provider's model. Its failures are left to the port's core,
    which logs them and falls back."""

    def __init__(self, provider: Provider) -> None:
        self._provider = provider

    def classify_expense(self, question: ExpenseQuestion) -> str | None:
        names = [name for name, _ in question.categories]
        expense = {
            "merchant": question.merchant,
            "memo": question.memo,
            "contact": question.contact,
            "cost_cents": question.cost_cents,
            "date": question.date.isoformat(),
            "time": question.time,
            "categories": dict(question.categories),
        }
        text = self._provider.answer(
            INSTRUCTIONS,
            json.dumps(expense, ensure_ascii=False),
            {
                "type": "object",
                "properties": {"category": {"enum": [*names, None]}},
                "required": ["category"],
                "additionalProperties": False,
            },
        )
        answer: str | None = json.loads(text)["category"]
        if answer is None:
            return None
        # The schema does not hold an enum's capitals: map them back to the list's name.
        return {name.casefold(): name for name in names}.get(answer.casefold(), answer)

    def propose_refund(self, question: RefundQuestion) -> list[tuple[int, int]] | None:
        text = self._provider.answer(
            REFUND_INSTRUCTIONS,
            json.dumps(dataclasses.asdict(question), ensure_ascii=False, default=str),
            {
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
            },
        )
        parts = json.loads(text)["refund"]
        if parts is None:
            return None
        return [(part["expense"], part["amount_cents"]) for part in parts]

    def propose_statement_template(
        self, question: TemplateQuestion
    ) -> TemplateProposal | None:
        text = self._provider.answer(
            TEMPLATE_INSTRUCTIONS,
            json.dumps(dataclasses.asdict(question), ensure_ascii=False),
            _template_schema(),
        )
        found = json.loads(text)["template"]
        if found is None:
            return None
        columns = {
            datum: found[datum]
            for datum in (
                "booking_date",
                "value_date",
                "text",
                "more_text",
                "amount",
                "balance",
            )
            if found[datum]
        }
        return TemplateProposal(
            bank_name=found["bank_name"],
            columns=columns,
            date_format=found["date_format"],
            decimal_mark=found["decimal_mark"],
            newest_first=found["newest_first"],
        )


def _template_schema() -> dict[str, Any]:
    text = {"type": "string"}
    return {
        "type": "object",
        "properties": {
            "template": {
                "anyOf": [
                    {
                        "type": "object",
                        "properties": {
                            "bank_name": text,
                            "booking_date": text,
                            "value_date": {"type": ["string", "null"]},
                            "text": text,
                            "more_text": {"type": ["string", "null"]},
                            "amount": text,
                            "balance": {"type": ["string", "null"]},
                            "date_format": text,
                            "decimal_mark": {"enum": [",", "."]},
                            "newest_first": {"type": "boolean"},
                        },
                        "required": [
                            "bank_name",
                            "booking_date",
                            "value_date",
                            "text",
                            "more_text",
                            "amount",
                            "balance",
                            "date_format",
                            "decimal_mark",
                            "newest_first",
                        ],
                        "additionalProperties": False,
                    },
                    {"type": "null"},
                ]
            }
        },
        "required": ["template"],
        "additionalProperties": False,
    }


def ai_from_env() -> AI | None:
    """The AI that AIBERFINANCE_AI_PROVIDER names, on the model in AIBERFINANCE_AI_MODEL;
    None, the fallbacks then proposing, when no provider is set or its key is not.
    Raises RuntimeError when the model is not set or the provider is unknown."""
    name = os.environ.get("AIBERFINANCE_AI_PROVIDER", "")
    if not name:
        return None
    model = os.environ.get("AIBERFINANCE_AI_MODEL", "")
    if not model:
        raise RuntimeError("AIBERFINANCE_AI_MODEL is not set")
    if name not in PROVIDERS:
        raise RuntimeError(
            f"AIBERFINANCE_AI_PROVIDER {name!r} is not one of {', '.join(PROVIDERS)}"
        )
    key_variable, provider = PROVIDERS[name]
    key = os.environ.get(key_variable, "")
    if not key:
        _log.warning("%s is not set: the service runs without the AI.", key_variable)
        return None
    return ModelAI(provider(key, model))
