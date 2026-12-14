"""The API test harness: a fresh temporary store per test, driven through HTTP."""

import os
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx2
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hypothesis import settings

from aiberfinance.ai import AI, ExpenseQuestion, RefundQuestion
from aiberfinance.api import create_app

# The generated tests run inside `make check`, so by default they try the same examples on
# every run: a red push can always be reproduced. HYPOTHESIS_PROFILE=hunt tries many more,
# new ones each time, to look for a failure by hand.
settings.register_profile("check", derandomize=True, max_examples=40, deadline=None)
settings.register_profile("hunt", max_examples=2000, deadline=None)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "check"))

CAPTURE_TOKEN = "test-capture-token"
DEMO_STARTUP_DATA = Path(__file__).parents[1] / "demo" / "startup.sql"
# Tests run on a fixed day: 5 November 2026, 13:00 in Madrid.
NOW = datetime(2026, 11, 5, 13, 0, tzinfo=ZoneInfo("Europe/Madrid"))
# Made-up notice in the exact shape Openbank sends; card **0000 is the demo debit card.
CARD_PURCHASE = (
    "Openbank info: pago con tu tarjeta **0000 el 03/11 13:45 por 12,40 EUR en "
    "SUPERMERCADO EJEMPLO ES."
)
# One of each other kind. No amount, nor what an expense has left, holds "0000" in
# cents, so the privacy test can look for the card's and the account's digits in every
# answer.
BIZUM_RECEIVED = "Has recibido un Bizum de 25,00  EUR de Ana López G. por Cena"
BIZUM_PURCHASE = (
    "Te informamos de que acabas de realizar una compra con BIZUM de 47,35  EUR en "
    "TIENDA EJEMPLO S.L."
)
TRANSFER_MADE = (
    "Has realizado una transferencia inmediata por importe de 1234,56 EUR desde tu "
    "cuenta **0000 el 02-11-2026 16:40. +info: 91 0000000"
)
# Invented: no real notice of a refund to a card has been seen yet. It takes the shape
# of a card purchase; replace it with the bank's wording once one arrives.
CARD_REFUND = (
    "Openbank info: devolución en tu tarjeta **0000 el 04/11 10:15 por 59,90 EUR de "
    "ZAPATERIA EJEMPLO ES."
)
TRANSFER_RECEIVED = (
    "Transferencia de 260,00 EUR recibida en tu cuenta ***0000. Puedes configurar "
    'estos avisos a tu gusto desde el apartado "Notificaciones” en la web y app. '
    "+info: 900000000"
)


@pytest.fixture(autouse=True)
def no_real_ai(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test reaches a real AI, even when run with the owner's .env loaded."""
    for name in (
        "AIBERFINANCE_AI_PROVIDER",
        "AIBERFINANCE_AI_MODEL",
        "AIBERFINANCE_ANTHROPIC_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def store_path(tmp_path: Path) -> Path:
    return tmp_path / "store.db"


class FakeAI:
    """The external AI behind its port: records every question and answers `answer`
    for an expense and `refund` for an incoming payment, None when it does not know;
    with `fails` it raises, as a timed-out call would."""

    def __init__(self) -> None:
        self.answer: str | None = None
        self.refund: list[tuple[int, int]] | None = None
        self.fails = False
        self.questions: list[ExpenseQuestion] = []
        self.refund_questions: list[RefundQuestion] = []

    def classify_expense(self, question: ExpenseQuestion) -> str | None:
        self.questions.append(question)
        if self.fails:
            raise TimeoutError("the fake AI does not answer")
        return self.answer

    def propose_refund(self, question: RefundQuestion) -> list[tuple[int, int]] | None:
        self.refund_questions.append(question)
        if self.fails:
            raise TimeoutError("the fake AI does not answer")
        return self.refund


@pytest.fixture
def ai() -> FakeAI:
    return FakeAI()


def demo_app(store_path: Path, ai: AI | None = None) -> FastAPI:
    """The service every test drives: the demo's start-up data and a fixed clock."""
    return create_app(
        store_path,
        capture_token=CAPTURE_TOKEN,
        startup_data=DEMO_STARTUP_DATA,
        now=lambda: NOW,
        ai=ai,
    )


@pytest.fixture
def api(store_path: Path, ai: FakeAI) -> Iterator[TestClient]:
    with TestClient(demo_app(store_path, ai)) as client:
        yield client


@pytest.fixture
def capture(api: TestClient) -> Callable[..., httpx2.Response]:
    """Post a notice the way the workflow does: raw text and the token header."""

    def post(raw_text: str, source: str = "openbank") -> httpx2.Response:
        return api.post(
            "/api/capture/notices",
            json={"source": source, "raw_text": raw_text},
            headers={"X-Api-Token": CAPTURE_TOKEN},
        )

    return post
