import logging
import re
import threading
from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path
from typing import Any

import httpx2
import pytest
from conftest import (
    BIZUM_PURCHASE,
    CAPTURE_TOKEN,
    CARD_PURCHASE,
    TRANSFER_MADE,
    FakeAI,
    demo_app,
)
from fastapi.testclient import TestClient

from aiberfinance.ai.port import (
    ExpenseQuestion,
    RefundQuestion,
    TemplateProposal,
    TemplateQuestion,
)

Capture = Callable[..., httpx2.Response]
MERCHANT = "SUPERMERCADO EJEMPLO ES"
FIRST_TIME = {
    "basis": "fallback",
    "reason": "No se parece a nada confirmado: va a Otros.",
    "alternative": None,
}
AI_UNAVAILABLE = {
    "basis": "ai_unavailable",
    "reason": "La IA no ha respondido: va a Otros.",
    "alternative": None,
}
REMEMBERED = f"La última vez en {MERCHANT} fue Alimentación."


def proposed(api: TestClient, movement_id: int) -> tuple[str, str, dict[str, Any]]:
    """A movement's status, category and proposal."""
    movement = api.get(f"/api/movements/{movement_id}").json()
    return movement["status"], movement["splits"][0]["category"], movement["proposal"]


def remembered_in_alimentacion(api: TestClient, capture: Capture) -> None:
    first = capture(CARD_PURCHASE).json()["movement_id"]
    api.put(f"/api/movements/{first}/splits", json={"category": "Alimentación"})


def test_with_no_rule_nor_memory_the_ais_answer_is_the_proposal(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    ai.answer = "Alimentación"

    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    assert proposed(api, movement_id) == (
        "pending",  # the AI only proposes
        "Alimentación",
        {
            "basis": "ai",
            "reason": "La IA lo pone en Alimentación.",
            "alternative": None,
        },
    )


def test_when_the_ai_agrees_with_memory_there_is_no_alternative(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    remembered_in_alimentacion(api, capture)
    ai.answer = "Alimentación"

    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    assert proposed(api, movement_id) == (
        "pending",
        "Alimentación",
        {"basis": "memory", "reason": REMEMBERED, "alternative": None},
    )


def test_when_the_ai_disagrees_with_memory_its_answer_is_the_alternative(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    remembered_in_alimentacion(api, capture)
    ai.answer = "Ocio"

    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    assert proposed(api, movement_id) == (
        "pending",
        "Alimentación",
        {
            "basis": "memory",
            "reason": REMEMBERED,
            "alternative": {"category": "Ocio"},
        },
    )
    inbox = api.get("/api/inbox").json()["movements"]
    assert [m["proposal"]["alternative"] for m in inbox] == [{"category": "Ocio"}]


def ai_warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.name == "aiberfinance.ai.port" and r.levelno == logging.WARNING
    ]


# None: it fails. Then a name that is no expense category: nonsense.
@pytest.mark.parametrize(
    ("answer", "kind"),
    [
        (None, "TimeoutError"),
        ("Restaurantes", "not an expense category"),
        ("Nómina", "not an expense category"),
    ],
)
def test_when_the_ai_fails_the_proposal_is_memory_or_otros_and_it_is_logged(
    api: TestClient,
    capture: Capture,
    ai: FakeAI,
    caplog: pytest.LogCaptureFixture,
    answer: str | None,
    kind: str,
) -> None:
    ai.answer = answer
    ai.fails = answer is None

    first = capture(CARD_PURCHASE)
    assert first.json()["status"] == "created"
    assert proposed(api, first.json()["movement_id"]) == (
        "pending",
        "Otros",
        AI_UNAVAILABLE,
    )

    api.put(
        f"/api/movements/{first.json()['movement_id']}/splits",
        json={"category": "Alimentación"},
    )
    second = capture(CARD_PURCHASE)
    assert second.json()["status"] == "created"
    assert proposed(api, second.json()["movement_id"]) == (
        "pending",
        "Alimentación",
        {"basis": "memory", "reason": REMEMBERED, "alternative": None},
    )
    assert len(ai.questions) == 2
    # One warning per failure, naming its kind and none of the expense's texts.
    warnings = ai_warnings(caplog)
    assert len(warnings) == 2
    for warning in warnings:
        assert kind in warning
        assert "SUPERMERCADO" not in warning
        assert answer is None or answer not in warning


def test_an_ai_that_does_not_know_falls_back_to_otros_without_a_warning(
    api: TestClient, capture: Capture, ai: FakeAI, caplog: pytest.LogCaptureFixture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    assert proposed(api, movement_id) == ("pending", "Otros", FIRST_TIME)
    assert len(ai.questions) == 1
    assert ai_warnings(caplog) == []


def test_a_rule_confirms_without_asking_the_ai(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    api.post("/api/rules", json={"match_text": "SUPERMERCADO", "category": "Hogar"})
    ai.answer = "Ocio"

    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    assert proposed(api, movement_id)[:2] == ("confirmed", "Hogar")
    assert ai.questions == []


def test_cash_and_hand_expenses_without_a_category_ask_the_ai_too(
    api: TestClient, ai: FakeAI
) -> None:
    ai.answer = "Ocio"

    cash = api.post(
        "/api/capture/cash",
        json={"amount_cents": 350, "memo": "Café"},
        headers={"X-Api-Token": CAPTURE_TOKEN},
    ).json()["movement_id"]
    by_hand = api.post(
        "/api/movements",
        json={
            "account": "Efectivo",
            "amount_cents": -1240,
            "date": "2026-11-04",
            "memo": "Cena",
        },
    ).json()["id"]

    for movement_id in (cash, by_hand):
        assert proposed(api, movement_id)[:2] == ("pending", "Ocio")
    assert [(q.memo, q.cost_cents, q.date) for q in ai.questions] == [
        ("Café", 350, date(2026, 11, 5)),
        ("Cena", 1240, date(2026, 11, 4)),
    ]


def test_the_ai_is_told_the_expense_and_every_expense_category_with_its_description(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    capture(CARD_PURCHASE)

    categories = api.get("/api/categories").json()["categories"]
    assert ai.questions == [
        ExpenseQuestion(
            merchant=MERCHANT,
            memo=None,
            contact=None,
            cost_cents=1240,
            date=date(2026, 11, 3),
            time="13:45",
            categories=tuple(
                (c["name"], c["description"])
                for c in categories
                if c["kind"] == "expense"
            ),
        )
    ]
    assert ("Ocio", "Restaurantes, bares, cine, viajes y deporte.") in (
        ai.questions[0].categories
    )


def test_no_card_or_account_digits_nor_long_numbers_reach_the_ai(
    capture: Capture, ai: FakeAI
) -> None:
    long_number = CARD_PURCHASE.replace(
        MERCHANT, "TIENDA EJEMPLO 4000 1234 5678 9010 ES"
    )
    # The card purchase names card **0000, the transfer the account's last four.
    for notice in (CARD_PURCHASE, TRANSFER_MADE, BIZUM_PURCHASE, long_number):
        assert capture(notice).json()["status"] == "created"

    assert len(ai.questions) == 4
    for question in ai.questions:
        for fragment in ("0000", "4000 1234", "5678 9010", "9010"):
            assert fragment not in repr(question)
        # No run of four or more digits, spaced or not, in any text it is told.
        for text in (question.merchant, question.memo, question.contact):
            assert not re.search(r"\d(?:\s?\d){3}", text or ""), text


class SilentAI:
    """Never answers until released: a hung call to the external AI."""

    def __init__(self) -> None:
        self.released = threading.Event()

    def classify_expense(self, question: ExpenseQuestion) -> str | None:
        self.released.wait()
        return "Ocio"

    def propose_refund(self, question: RefundQuestion) -> list[tuple[int, int]] | None:
        self.released.wait()
        return None

    def propose_statement_template(
        self, question: TemplateQuestion
    ) -> TemplateProposal | None:
        self.released.wait()
        return None


@pytest.fixture
def silent_ai() -> Iterator[SilentAI]:
    ai = SilentAI()
    yield ai
    ai.released.set()


def test_capture_does_not_wait_for_an_ai_that_hangs(
    store_path: Path,
    silent_ai: SilentAI,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "aiberfinance.ai.port.DEADLINE_SECONDS", 0.5
    )  # the real one is slow
    with TestClient(demo_app(store_path, silent_ai)) as api:
        answer = api.post(
            "/api/capture/notices",
            json={"source": "openbank", "raw_text": CARD_PURCHASE},
            headers={"X-Api-Token": CAPTURE_TOKEN},
        )

        assert answer.json()["status"] == "created"
        assert proposed(api, answer.json()["movement_id"]) == (
            "pending",
            "Otros",
            AI_UNAVAILABLE,
        )
        [warning] = ai_warnings(caplog)
        assert "no answer within" in warning
        assert "SUPERMERCADO" not in warning
