"""An upload shows its progress, so it gives the AI more time than capture, asks once more
what failed and says what it decided without an answer."""

import contextlib
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    CARD_PURCHASE,
    Capture,
    FakeAI,
    card_purchase_line,
    demo_app,
    openbank_account_file,
    upload,
)
from fastapi.testclient import TestClient
from test_asking_the_ai_for_an_expense_category import ai_warnings
from test_asking_the_configured_ai_for_an_expense_category import (
    KEY,
    MODEL,
    FakeAnthropic,
    anthropic,
    message,
)
from test_correcting_the_amount_when_a_line_joins import TIPPED, captured
from test_uploading_a_statement_of_an_unknown_format import (
    FILE_NAME,
    NOVEMBER,
    PROPOSAL,
)

from aiberfinance.ai.port import (
    ExpenseQuestion,
    RefundQuestion,
    TemplateProposal,
    TemplateQuestion,
)
from aiberfinance.ai.providers import ModelAI
from aiberfinance.ai.providers.anthropic import AnthropicProvider

__all__ = ["anthropic"]  # a fixture

CINEMA = card_purchase_line("01/11/2026", "CINES EJEMPLO", "-41,13", "958,87")
SHOP = card_purchase_line("02/11/2026", "FERRETERIA EJEMPLO", "-23,47", "935,40")
PAYMENT = (
    "05/11/2026",
    "05/11/2026",
    "BIZUM DE ANA L G CONCEPTO Peli",
    "18,35",
    "953,75",
)
TWO_EXPENSES_AND_A_PAYMENT = openbank_account_file(PAYMENT, SHOP, CINEMA)


def uploaded(api: TestClient, content: bytes) -> dict[str, Any]:
    answer = upload(api, ("cuenta.xls", content), load_before_start=True)
    (file,) = answer.json()["files"]
    assert file["outcome"] == "imported"
    assert isinstance(file, dict)
    return file


def payment_of(api: TestClient) -> dict[str, Any]:
    """The upload's payment, as the Inbox shows it."""
    [found] = [
        m
        for m in api.get("/api/inbox").json()["movements"]
        if m["amount_cents"] == 1835 and m["memo"] == "Peli"
    ]
    assert isinstance(found, dict)
    return found


class FailsFirst(FakeAI):
    """Fails each question the first time it is asked."""

    def __init__(self) -> None:
        super().__init__()
        self.asked: Counter[object] = Counter()

    def _fail_once(self, question: object) -> None:
        self.asked[question] += 1
        if self.asked[question] == 1:
            raise TimeoutError("the fake AI does not answer yet")

    def classify_expense(self, question: ExpenseQuestion) -> str | None:
        self._fail_once(question)
        return "Ocio"

    def propose_refund(self, question: RefundQuestion) -> list[tuple[int, int]] | None:
        self._fail_once(question)
        cinema = next(e for e in question.expenses if "CINES" in (e.merchant or ""))
        return [(cinema.id, question.amount_cents)]

    def propose_statement_template(
        self, question: TemplateQuestion
    ) -> TemplateProposal | None:
        self._fail_once(question)
        return PROPOSAL


def test_an_upload_uses_an_answer_slower_than_captures_deadline_and_capture_does_not(
    store_path: Path, anthropic: FakeAnthropic, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The whole way to the provider: its own timeout has to follow the deadline too.
    monkeypatch.setattr("aiberfinance.ai.port.DEADLINE_SECONDS", 0.2)
    handler: Any = anthropic.server.RequestHandlerClass

    class Slow(handler):  # type: ignore[misc]
        def do_POST(self) -> None:
            time.sleep(0.5)
            with contextlib.suppress(BrokenPipeError):  # capture gave up
                super().do_POST()

    anthropic.server.RequestHandlerClass = Slow
    anthropic.reply = message('{"category": "Ocio"}')
    with TestClient(
        demo_app(store_path, ModelAI(AnthropicProvider(KEY, MODEL)))
    ) as api:
        file = uploaded(api, openbank_account_file(SHOP))
        assert file["steps"]["expenses"] == {"total": 1, "asked": 1, "failed": 0}
        [created] = file["movements_created"]
        assert api.get(f"/api/movements/{created}").json()["proposal"]["basis"] == "ai"

        captured = api.post(
            "/api/capture/notices",
            json={"source": "openbank", "raw_text": CARD_PURCHASE},
            headers={"X-Api-Token": "test-capture-token"},
        ).json()["movement_id"]
        found = api.get(f"/api/movements/{captured}").json()
        assert found["proposal"]["basis"] == "ai_unavailable"


def test_a_question_that_fails_once_is_asked_again_and_its_answer_used(
    store_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    ai = FailsFirst()
    with TestClient(demo_app(store_path, ai)) as api:
        file = uploaded(api, TWO_EXPENSES_AND_A_PAYMENT)

        assert file["steps"]["expenses"] == {"total": 2, "asked": 2, "failed": 0}
        assert file["steps"]["payments"] == {"total": 1, "asked": 1, "failed": 0}
        assert "La IA" not in file["summary"]
        assert payment_of(api)["proposal"]["reason"] == (
            "Reembolso de CINES EJEMPLO del 01/11: lo propone la IA."
        )
    assert set(ai.asked.values()) == {2}
    assert all("asked again" in warning for warning in ai_warnings(caplog))


def test_the_columns_of_an_unknown_format_are_asked_again_too(store_path: Path) -> None:
    with TestClient(demo_app(store_path, FailsFirst())) as api:
        (file,) = upload(api, (FILE_NAME, NOVEMBER)).json()["files"]

    assert file["outcome"] == "needs_review"


def test_what_fails_twice_falls_back_and_the_summary_and_the_inbox_say_so(
    api: TestClient, ai: FakeAI, caplog: pytest.LogCaptureFixture
) -> None:
    ai.fails = True

    file = uploaded(api, TWO_EXPENSES_AND_A_PAYMENT)

    assert (len(ai.questions), len(ai.refund_questions)) == (4, 2)
    assert file["steps"]["payments"] == {"total": 1, "asked": 1, "failed": 1}
    assert file["summary"].endswith(
        "3 movimientos nuevos. La IA no ha respondido a 3 preguntas: se han decidido "
        "sin ella."
    )
    assert payment_of(api)["proposal"] == {
        "basis": "search",
        "reason": "La IA no ha respondido. Reembolso de FERRETERIA EJEMPLO del 02/11: "
        "el gasto más reciente de los últimos 30 días donde cabe.",
        "alternative": None,
    }
    # Once per try of each question, however many times the upload reads its answer.
    assert len(ai_warnings(caplog)) == 6


def test_one_question_without_an_answer_is_said_in_the_singular(
    api: TestClient, ai: FakeAI
) -> None:
    ai.fails = True

    file = uploaded(api, openbank_account_file(SHOP))

    assert file["summary"].endswith(
        "La IA no ha respondido a 1 pregunta: se ha decidido sin ella."
    )


def test_an_answer_that_does_not_fit_counts_as_failed(
    api: TestClient, ai: FakeAI
) -> None:
    ai.answer, ai.refund = "Ninguna", [(999_999, 1835)]

    file = uploaded(api, TWO_EXPENSES_AND_A_PAYMENT)

    assert file["steps"]["expenses"]["failed"] == 2
    assert file["steps"]["payments"]["failed"] == 1
    assert payment_of(api)["proposal"]["reason"].startswith("La IA no ha respondido. ")


def test_a_payment_the_ai_answers_later_no_longer_says_it_did_not(
    api: TestClient, ai: FakeAI, capture: Capture
) -> None:
    ai.fails = True
    uploaded(api, TWO_EXPENSES_AND_A_PAYMENT)
    ai.fails = False

    # A new expense has the pending payment searched again.
    capture(CARD_PURCHASE.replace("12,40", "30,20"))

    assert "La IA no ha respondido" not in payment_of(api)["proposal"]["reason"]
    [change] = api.get("/api/changes").json()["changes"][:1]
    assert api.post(f"/api/changes/{change['id']}/undo").status_code == 200
    assert "La IA no ha respondido" in payment_of(api)["proposal"]["reason"]


def test_a_few_questions_are_asked_at_a_time_after_the_first(store_path: Path) -> None:
    ai = FakeAI()
    lock = threading.Lock()
    together = threading.Barrier(4, timeout=5)
    at_once: list[int] = []
    waiting = 0

    def classify(question: ExpenseQuestion) -> str:
        nonlocal waiting
        with lock:
            waiting += 1
            at_once.append(waiting)
            first = len(at_once) == 1
        if not first:
            together.wait()  # breaks, and the question fails, unless four wait at once
        with lock:
            waiting -= 1
        return "Ocio"

    ai.classify_expense = classify  # type: ignore[method-assign]
    lines = [
        card_purchase_line(f"0{day}/10/2026", f"{name} EJEMPLO", "-7,31", "900,00")
        for day, name in enumerate(
            ("LIBRERIA", "FERRETERIA", "ZAPATERIA", "PAPELERIA", "FLORISTERIA"), 1
        )
    ]
    with TestClient(demo_app(store_path, ai)) as api:
        file = uploaded(api, openbank_account_file(*reversed(lines)))

    assert file["steps"]["expenses"] == {"total": 5, "asked": 5, "failed": 0}
    assert at_once[0] == 1
    assert max(at_once) == 4


def test_separating_a_join_asks_once_as_the_owner_waits_for_it(
    api: TestClient, ai: FakeAI, capture: Capture
) -> None:
    movement_id = captured(api, capture)
    uploaded(api, openbank_account_file(TIPPED))
    ai.questions.clear()
    ai.fails = True

    assert api.post(f"/api/movements/{movement_id}/unjoin").status_code == 200

    assert len(ai.questions) == 1


def test_an_upload_stops_asking_an_ai_that_answers_nothing(
    api: TestClient, ai: FakeAI, caplog: pytest.LogCaptureFixture
) -> None:
    # Each question to an AI that hangs takes both tries' time: asking them all would
    # outlast the web's wait.
    ai.fails = True
    lines = [
        card_purchase_line(f"{day:02}/10/2026", f"COMERCIO{day}", "-7,31", "900,00")
        for day in range(1, 21)
    ]

    file = uploaded(api, openbank_account_file(PAYMENT, *reversed(lines)))

    assert file["steps"]["expenses"] == {"total": 20, "asked": 20, "failed": 20}
    assert file["steps"]["payments"]["failed"] == file["steps"]["payments"]["total"]
    # The lone first one and the four at a time after it, and at most the three that
    # had started when the last of those failed; twice each.
    assert len({q.merchant for q in ai.questions}) <= 8
    assert ai.refund_questions == []
    assert any("not asked the rest" in warning for warning in ai_warnings(caplog))
    assert payment_of(api)["proposal"]["reason"].startswith("La IA no ha respondido. ")
