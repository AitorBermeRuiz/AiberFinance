"""The configured AI, on a provider's API made up on this machine (Anthropic's): nothing
here reaches a real one."""

import json
import logging
import re
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from conftest import CAPTURE_TOKEN, CARD_PURCHASE, DEMO_STARTUP_DATA, demo_app
from fastapi.testclient import TestClient
from test_asking_the_ai_for_an_expense_category import (
    AI_UNAVAILABLE,
    FIRST_TIME,
    Capture,
    ai_warnings,
    proposed,
)

from aiberfinance.ai.providers import ModelAI
from aiberfinance.ai.providers.anthropic import AnthropicProvider
from aiberfinance.api import app_from_env

KEY = "test-anthropic-key"
MODEL = "claude-test-model"


def message(text: str, stop_reason: str = "end_turn") -> dict[str, Any]:
    """A Messages API answer with one text block."""
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": MODEL,
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 700, "output_tokens": 9},
    }


class FakeAnthropic:
    """The Anthropic API on this machine: records every request and answers `reply`
    with `status`."""

    def __init__(self) -> None:
        self.status = 200
        self.reply = message('{"category": "Ocio"}')
        self.requests: list[dict[str, Any]] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers["Content-Length"]))
                fake.requests.append(
                    {
                        "path": self.path,
                        "auth": self.headers["Authorization"],
                        "body": json.loads(body),
                    }
                )
                answer = json.dumps(fake.reply).encode()
                self.send_response(fake.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(answer)))
                self.end_headers()
                self.wfile.write(answer)

            def log_message(self, *_: Any) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)


@pytest.fixture
def anthropic(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeAnthropic]:
    fake = FakeAnthropic()
    threading.Thread(
        target=fake.server.serve_forever, args=(0.005,), daemon=True
    ).start()  # a short poll, so shutdown does not wait half a second
    monkeypatch.setenv(
        "AIBERFINANCE_ANTHROPIC_BASE_URL", f"http://127.0.0.1:{fake.server.server_port}"
    )
    yield fake
    fake.server.shutdown()
    fake.server.server_close()


@pytest.fixture
def api(store_path: Path, anthropic: FakeAnthropic) -> Iterator[TestClient]:
    with TestClient(
        demo_app(store_path, ModelAI(AnthropicProvider(KEY, MODEL)))
    ) as client:
        yield client


def test_the_models_category_is_the_proposal(api: TestClient, capture: Capture) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    assert proposed(api, movement_id) == (
        "pending",
        "Ocio",
        {"basis": "ai", "reason": "La IA lo pone en Ocio.", "alternative": None},
    )


def test_the_model_is_asked_for_one_of_the_expense_categories_and_no_card_digits(
    api: TestClient, capture: Capture, anthropic: FakeAnthropic
) -> None:
    capture(CARD_PURCHASE)

    [request] = anthropic.requests
    body = request["body"]
    expense_categories = [
        c["name"]
        for c in api.get("/api/categories").json()["categories"]
        if c["kind"] == "expense"
    ]
    assert request["path"] == "/v1/messages"
    assert request["auth"] == f"Bearer {KEY}"
    assert body["model"] == MODEL
    schema = body["output_config"]["format"]["schema"]
    assert schema["properties"]["category"]["enum"] == [*expense_categories, None]
    assert "SUPERMERCADO EJEMPLO ES" in json.dumps(body)
    assert "0000" not in json.dumps(body)


def test_the_sdks_own_address_variable_does_not_redirect_the_calls(
    api: TestClient,
    capture: Capture,
    anthropic: FakeAnthropic,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A shell's ANTHROPIC_BASE_URL (a proxy, another tool's gateway) must not receive the
    # key and the expenses.
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:1")

    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    assert proposed(api, movement_id)[1] == "Ocio"
    assert len(anthropic.requests) == 1


def test_a_model_that_thinks_before_it_answers_has_room_to_finish(
    api: TestClient, capture: Capture, anthropic: FakeAnthropic
) -> None:
    anthropic.reply = message('{"category": "Ocio"}')
    anthropic.reply["content"].insert(
        0, {"type": "thinking", "thinking": "Un restaurante…", "signature": "s"}
    )

    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    assert proposed(api, movement_id)[1] == "Ocio"
    # A thinking model spends its tokens on thinking first: a real one used over 100 on
    # an unclear expense, and a cut answer is a fallback.
    assert anthropic.requests[0]["body"]["max_tokens"] >= 1024


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_an_answer_refused_or_cut_short_falls_back(
    api: TestClient,
    capture: Capture,
    anthropic: FakeAnthropic,
    caplog: pytest.LogCaptureFixture,
    stop_reason: str,
) -> None:
    anthropic.reply = message('{"category": "Ocio"}', stop_reason)

    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    assert proposed(api, movement_id) == ("pending", "Otros", AI_UNAVAILABLE)
    [warning] = ai_warnings(caplog)
    assert stop_reason in warning


def test_an_answer_that_is_not_json_falls_back(
    api: TestClient,
    capture: Capture,
    anthropic: FakeAnthropic,
    caplog: pytest.LogCaptureFixture,
) -> None:
    anthropic.reply = message('{"category": "Oc')

    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    assert proposed(api, movement_id) == ("pending", "Otros", AI_UNAVAILABLE)
    assert len(ai_warnings(caplog)) == 1


def test_a_category_in_other_capitals_is_that_category(
    api: TestClient, capture: Capture, anthropic: FakeAnthropic
) -> None:
    anthropic.reply = message('{"category": "ocio"}')

    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    assert proposed(api, movement_id)[1] == "Ocio"


def test_a_model_that_does_not_know_leaves_the_ordinary_fallback(
    api: TestClient,
    capture: Capture,
    anthropic: FakeAnthropic,
    caplog: pytest.LogCaptureFixture,
) -> None:
    anthropic.reply = message('{"category": null}')

    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    assert proposed(api, movement_id) == ("pending", "Otros", FIRST_TIME)
    assert ai_warnings(caplog) == []


def test_an_overloaded_api_is_asked_once_and_capture_falls_back(
    api: TestClient,
    capture: Capture,
    anthropic: FakeAnthropic,
    caplog: pytest.LogCaptureFixture,
) -> None:
    anthropic.status = 529
    anthropic.reply = {
        "type": "error",
        "error": {"type": "overloaded_error", "message": "Overloaded"},
    }

    answer = capture(CARD_PURCHASE).json()

    assert answer["status"] == "created"
    assert proposed(api, answer["movement_id"]) == ("pending", "Otros", AI_UNAVAILABLE)
    assert len(anthropic.requests) == 1  # no retry: the deadline has no room for one
    [warning] = ai_warnings(caplog)
    assert "OverloadedError 529" in warning


def start_from_env(store_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("AIBERFINANCE_STORE", str(store_path))
    monkeypatch.setenv("AIBERFINANCE_CAPTURE_TOKEN", CAPTURE_TOKEN)
    monkeypatch.setenv("AIBERFINANCE_STARTUP_DATA", str(DEMO_STARTUP_DATA))
    return TestClient(app_from_env())


def post_notice(api: TestClient) -> int:
    answer = api.post(
        "/api/capture/notices",
        json={"source": "openbank", "raw_text": CARD_PURCHASE},
        headers={"X-Api-Token": CAPTURE_TOKEN},
    )
    movement_id: int = answer.json()["movement_id"]
    return movement_id


def configure(
    monkeypatch: pytest.MonkeyPatch,
    provider: str | None = "anthropic",
    model: str | None = MODEL,
    key: str | None = KEY,
) -> None:
    """The AI's variables: each one None is absent."""
    for name, value in [
        ("AIBERFINANCE_AI_PROVIDER", provider),
        ("AIBERFINANCE_AI_MODEL", model),
        ("AIBERFINANCE_ANTHROPIC_API_KEY", key),
    ]:
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)


def test_the_environment_gives_the_provider_the_model_and_the_key(
    store_path: Path, monkeypatch: pytest.MonkeyPatch, anthropic: FakeAnthropic
) -> None:
    configure(monkeypatch, model="claude-other-model")

    with start_from_env(store_path, monkeypatch) as api:
        movement_id = post_notice(api)

        assert proposed(api, movement_id)[2]["basis"] == "ai"
    [request] = anthropic.requests
    assert (request["auth"], request["body"]["model"]) == (
        f"Bearer {KEY}",
        "claude-other-model",
    )


def test_without_a_provider_the_service_runs_without_the_ai(
    store_path: Path, monkeypatch: pytest.MonkeyPatch, anthropic: FakeAnthropic
) -> None:
    configure(monkeypatch, provider=None)

    with start_from_env(store_path, monkeypatch) as api:
        movement_id = post_notice(api)

        assert proposed(api, movement_id) == ("pending", "Otros", FIRST_TIME)
    assert anthropic.requests == []


def test_a_provider_without_a_model_refuses_to_start(
    store_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    configure(monkeypatch, model=None)

    with pytest.raises(RuntimeError, match="AIBERFINANCE_AI_MODEL"):
        start_from_env(store_path, monkeypatch)


def test_an_unknown_provider_refuses_to_start_naming_the_known_ones(
    store_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    configure(monkeypatch, provider="ejemplo")

    with pytest.raises(RuntimeError, match="AIBERFINANCE_AI_PROVIDER") as refusal:
        start_from_env(store_path, monkeypatch)
    assert "ejemplo" in str(refusal.value)
    assert "anthropic" in str(refusal.value)


def test_without_the_providers_key_the_service_runs_without_the_ai(
    store_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    anthropic: FakeAnthropic,
    caplog: pytest.LogCaptureFixture,
) -> None:
    configure(monkeypatch, key=None)

    with start_from_env(store_path, monkeypatch) as api:
        movement_id = post_notice(api)

        assert proposed(api, movement_id) == ("pending", "Otros", FIRST_TIME)
    assert anthropic.requests == []
    [warning] = [
        r.getMessage()
        for r in caplog.records
        if r.levelno == logging.WARNING and r.name.startswith("aiberfinance.ai")
    ]
    assert "AIBERFINANCE_ANTHROPIC_API_KEY" in warning


@pytest.mark.parametrize(
    "memo",
    [
        "tarjeta **0000",
        "cuenta **1234",
        "4000-1234-5678-9010",
        "4000-1234-2026-1994",
        "4000.1234.5678.2026",
        "4000/1234/5678/2026",
    ],
)
def test_no_card_or_account_digits_leave_for_the_provider(
    api: TestClient, anthropic: FakeAnthropic, memo: str
) -> None:
    answer = api.post(
        "/api/capture/cash",
        json={"amount_cents": 350, "memo": memo},
        headers={"X-Api-Token": CAPTURE_TOKEN},
    )

    assert answer.json()["status"] == "created"
    [request] = anthropic.requests
    expense = json.loads(request["body"]["messages"][0]["content"])
    assert re.search(r"\d{4}", expense["memo"]) is None


def test_a_stop_reason_the_api_does_not_have_is_not_logged(
    api: TestClient,
    capture: Capture,
    anthropic: FakeAnthropic,
    caplog: pytest.LogCaptureFixture,
) -> None:
    anthropic.reply = message('{"category": "Ocio"}', "SUPERMERCADO EJEMPLO ES")

    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    assert proposed(api, movement_id) == ("pending", "Otros", AI_UNAVAILABLE)
    [warning] = ai_warnings(caplog)
    assert "stop reason unknown" in warning
    assert "SUPERMERCADO" not in warning


def test_a_year_in_a_memo_reaches_the_provider(
    api: TestClient, anthropic: FakeAnthropic
) -> None:
    api.post(
        "/api/capture/cash",
        json={"amount_cents": 350, "memo": "Cena de fin de 2026 en 1999-style"},
        headers={"X-Api-Token": CAPTURE_TOKEN},
    )

    [request] = anthropic.requests
    expense = json.loads(request["body"]["messages"][0]["content"])
    assert expense["memo"] == "Cena de fin de 2026 en 1999-style"
