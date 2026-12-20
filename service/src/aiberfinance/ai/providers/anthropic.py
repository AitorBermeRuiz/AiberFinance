"""The Anthropic API as a model provider: the only code that names it."""

import os
from typing import Any, get_args

from anthropic import Anthropic
from anthropic.types import StopReason, TextBlock

from aiberfinance.ai import port
from aiberfinance.ai.port import AIUnavailable


class AnthropicProvider:
    def __init__(self, api_key: str, model: str) -> None:
        # The core gives up at its deadline: a longer call or a retry would only spend
        # money on an answer nobody reads.
        # An explicit address: the SDK would otherwise follow a shell's ANTHROPIC_BASE_URL
        # with the key and the expenses. Tests point it at their made-up API.
        self._client = Anthropic(
            api_key=api_key,
            base_url=os.environ.get(
                "AIBERFINANCE_ANTHROPIC_BASE_URL", "https://api.anthropic.com"
            ),
            timeout=port.DEADLINE_SECONDS,
            max_retries=0,
        )
        self._model = model

    def answer(self, instructions: str, content: str, schema: dict[str, Any]) -> str:
        message = self._client.messages.create(
            model=self._model,
            # Room for a model that thinks first: its thinking counts against this.
            max_tokens=1024,
            system=instructions,
            messages=[{"role": "user", "content": content}],
            output_config={"format": {"type": "json_schema", "schema": schema}},
        )
        if message.stop_reason != "end_turn":  # a refusal or a cut answer
            # Only a reason the API has: the text goes to the log.
            known = message.stop_reason in get_args(StopReason)
            raise AIUnavailable(
                f"stop reason {message.stop_reason if known else 'unknown'}"
            )
        return next(b.text for b in message.content if isinstance(b, TextBlock))
