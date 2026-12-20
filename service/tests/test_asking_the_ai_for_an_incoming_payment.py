"""The AI proposes an incoming payment: it reads amounts written in the memo, and is
asked for every payment, its answer being step 8 or the alternative to the code's."""

import re
from collections.abc import Callable
from datetime import date
from typing import Any

import httpx2
import pytest
from conftest import FakeAI
from fastapi.testclient import TestClient
from test_asking_the_ai_for_an_expense_category import ai_warnings
from test_proposing_a_split_among_consecutive_expenses import expense, refund

from aiberfinance.ai.port import CandidateExpense, RefundQuestion

Capture = Callable[..., httpx2.Response]
# Bizums arrive on 05/11 at 13:00.
MEMO_AMOUNTS = "29,58 restaurante 11,79 copas"  # 41,37 €


def bizum(capture: Capture, amount: str, memo: str) -> int:
    """A made-up received Bizum from Ana López G.; its id."""
    notice = f"Has recibido un Bizum de {amount}  EUR de Ana López G. por {memo}"
    movement_id: int = capture(notice).json()["movement_id"]
    return movement_id


def income(cents: int) -> dict[str, object]:
    return {
        "amount_cents": cents,
        "kind": "income",
        "category": "Otros ingresos",
        "refund_of": None,
    }


def movement(api: TestClient, movement_id: int) -> dict[str, Any]:
    found: dict[str, Any] = api.get(f"/api/movements/{movement_id}").json()
    return found


def dinner_and_drinks(capture: Capture, ai: FakeAI) -> tuple[int, int]:
    """Two consecutive Ocio expenses on 04/11: 52,61 € and 33,79 €."""
    return (
        expense(capture, ai, "04/11 21:10", "52,61", "RESTAURANTE EJEMPLO ES", "Ocio"),
        expense(capture, ai, "04/11 23:20", "33,79", "BAR EJEMPLO ES", "Ocio"),
    )


def cinema_and_supermarket(capture: Capture, ai: FakeAI) -> tuple[int, int]:
    """A 41,13 € cinema on 03/11 and a 23,47 € supermarket on 04/11: a payment of
    18,35 € fits in both, and in the last, so no step before 8 splits it."""
    return (
        expense(capture, ai, "03/11 18:05", "41,13", "CINES EJEMPLO ES", "Ocio"),
        expense(
            capture,
            ai,
            "04/11 10:40",
            "23,47",
            "SUPERMERCADO EJEMPLO ES",
            "Alimentación",
        ),
    )


def test_amounts_in_the_memo_that_sum_the_payment_are_read_by_the_ai(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    dinner, drinks = dinner_and_drinks(capture, ai)
    ai.refund = [(dinner, 2958), (drinks, 1179)]

    payment = bizum(capture, "41,37", MEMO_AMOUNTS)

    found = movement(api, payment)
    assert found["status"] == "pending"
    assert found["splits"] == [refund(dinner, 2958), refund(drinks, 1179)]
    assert found["proposal"] == {
        "basis": "memo_amounts",
        "reason": "El concepto trae importes y la IA lo ha propuesto según ellos.",
        "alternative": None,
    }
    assert ai.refund_questions == [
        RefundQuestion(
            contact="Ana López G.",
            memo=MEMO_AMOUNTS,
            amount_cents=4137,
            date=date(2026, 11, 5),
            time="13:02",  # it arrived after the two expenses, a minute apart each
            expenses=(
                CandidateExpense(
                    drinks,
                    "BAR EJEMPLO ES",
                    None,
                    "Ocio",
                    date(2026, 11, 4),
                    "23:20",
                    3379,
                ),
                CandidateExpense(
                    dinner,
                    "RESTAURANTE EJEMPLO ES",
                    None,
                    "Ocio",
                    date(2026, 11, 4),
                    "21:10",
                    5261,
                ),
            ),
        )
    ]


def test_amounts_in_the_memo_the_ai_does_not_read_go_to_the_consecutive_expenses(
    api: TestClient, capture: Capture, ai: FakeAI, caplog: pytest.LogCaptureFixture
) -> None:
    dinner, drinks = dinner_and_drinks(capture, ai)
    ai.fails = True

    payment = bizum(capture, "41,37", MEMO_AMOUNTS)

    found = movement(api, payment)
    # Not the restaurant the memo names: its amounts say it is split. 1617,93 and
    # 2519,07: the missing cent goes to the largest fraction.
    assert found["splits"] == [refund(drinks, 1618), refund(dinner, 2519)]
    assert found["proposal"]["basis"] == "series"
    assert found["proposal"]["alternative"] is None
    [warning] = ai_warnings(caplog)
    assert "propose a refund" in warning


def test_the_ai_proposes_the_refund_of_one_expense(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    cinema, _ = cinema_and_supermarket(capture, ai)
    ai.refund = [(cinema, 1835)]

    payment = bizum(capture, "18,35", "peli")

    found = movement(api, payment)
    assert found["splits"] == [refund(cinema, 1835)]
    assert found["proposal"] == {
        "basis": "ai",
        "reason": "Reembolso de CINES EJEMPLO ES del 03/11: lo propone la IA.",
        "alternative": None,
    }


def test_the_ai_splits_a_payment_among_expenses_and_the_rest_is_income(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    cinema, supermarket = cinema_and_supermarket(capture, ai)
    ai.refund = [(cinema, 1000), (supermarket, 535)]

    payment = bizum(capture, "18,35", "peli y compra")

    found = movement(api, payment)
    assert found["splits"] == [
        refund(cinema, 1000),
        refund(supermarket, 535),
        income(300),
    ]
    assert found["proposal"] == {
        "basis": "ai_split",
        "reason": "La IA lo reparte entre varios gastos.",
        "alternative": None,
    }


def test_the_ai_says_a_payment_is_not_a_refund(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    cinema_and_supermarket(capture, ai)
    ai.refund = []

    payment = bizum(capture, "18,35", "regalo")

    found = movement(api, payment)
    assert found["splits"] == [income(1835)]
    assert found["proposal"] == {
        "basis": "ai",
        "reason": "La IA lo pone en Otros ingresos.",
        "alternative": None,
    }


def test_when_the_ai_does_not_answer_the_latest_expense_it_fits_is_proposed(
    api: TestClient, capture: Capture, ai: FakeAI, caplog: pytest.LogCaptureFixture
) -> None:
    _, supermarket = cinema_and_supermarket(capture, ai)
    ai.fails = True

    payment = bizum(capture, "18,35", "peli")

    found = movement(api, payment)
    assert found["splits"] == [refund(supermarket, 1835)]
    assert found["proposal"]["basis"] == "search"
    [warning] = ai_warnings(caplog)
    assert "propose a refund" in warning


def test_the_ais_answer_is_the_alternative_to_a_memo_naming_a_merchant(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    cinema, supermarket = cinema_and_supermarket(capture, ai)
    ai.refund = [(supermarket, 1835)]

    payment = bizum(capture, "18,35", "cine")

    found = movement(api, payment)
    assert found["splits"] == [refund(cinema, 1835)]
    assert found["proposal"] == {
        "basis": "memo_merchant",
        "reason": "Reembolso de CINES EJEMPLO ES del 03/11: el concepto nombra su "
        "comercio.",
        "alternative": {
            "parts": [
                {"amount_cents": 1835, "refund_of": supermarket, "category": None}
            ]
        },
    }


def test_the_ai_saying_not_a_refund_is_the_alternative_to_the_codes_split(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    dinner, drinks = dinner_and_drinks(capture, ai)
    ai.refund = []

    payment = bizum(capture, "41,37", "cena y copas")

    found = movement(api, payment)
    assert found["splits"] == [refund(drinks, 1618), refund(dinner, 2519)]
    alternative = {
        "parts": [
            {"amount_cents": 4137, "refund_of": None, "category": "Otros ingresos"}
        ]
    }
    assert found["proposal"]["basis"] == "series"
    assert found["proposal"]["alternative"] == alternative
    inbox = api.get("/api/inbox").json()["movements"]
    assert [m["proposal"]["alternative"] for m in inbox if m["id"] == payment] == [
        alternative
    ]


def test_when_the_ai_agrees_with_the_code_there_is_no_alternative(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    cinema, _ = cinema_and_supermarket(capture, ai)
    ai.refund = [(cinema, 1835)]

    payment = bizum(capture, "18,35", "cine")

    assert movement(api, payment)["proposal"] == {
        "basis": "memo_merchant",
        "reason": "Reembolso de CINES EJEMPLO ES del 03/11: el concepto nombra su "
        "comercio.",
        "alternative": None,
    }


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param(
            lambda cinema, supermarket, kiosk: [(cinema + supermarket + kiosk, 1835)],
            id="unknown",  # above every id of the four movements
        ),
        pytest.param(
            lambda cinema, supermarket, kiosk: [(cinema, 1835), (supermarket, 1)],
            id="above-the-payment",
        ),
        pytest.param(
            lambda cinema, supermarket, kiosk: [(kiosk, 214)],
            id="above-what-it-has-left",
        ),
        pytest.param(
            lambda cinema, supermarket, kiosk: [(cinema, 900), (cinema, 935)],
            id="repeated",
        ),
        pytest.param(lambda cinema, supermarket, kiosk: [(cinema, 0)], id="zero"),
    ],
)
def test_an_answer_that_does_not_fit_falls_back_as_no_answer(
    api: TestClient,
    capture: Capture,
    ai: FakeAI,
    caplog: pytest.LogCaptureFixture,
    answer: Callable[[int, int, int], list[tuple[int, int]]],
) -> None:
    kiosk = expense(capture, ai, "02/11 09:15", "2,13", "KIOSCO EJEMPLO ES", "Ocio")
    cinema, supermarket = cinema_and_supermarket(capture, ai)
    ai.refund = answer(cinema, supermarket, kiosk)

    payment = bizum(capture, "18,35", "peli")

    found = movement(api, payment)
    assert found["splits"] == [refund(supermarket, 1835)]
    assert found["proposal"]["basis"] == "search"
    [warning] = ai_warnings(caplog)
    assert "propose a refund" in warning


def test_no_card_or_account_digits_reach_the_ai(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    entry = {
        "account": "Efectivo",
        "amount_cents": -2347,
        "date": "2026-11-04",
        "memo": "entradas cuenta 12345678",
    }
    assert api.post("/api/movements", json=entry).status_code == 200

    bizum(capture, "18,35", "peli tarjeta 4000-1234-5678-9010")

    [question] = ai.refund_questions
    texts = [question.memo, *(e.memo for e in question.expenses)]
    assert all(t and re.search(r"\d{4}", t) is None for t in texts)


def test_an_income_entered_by_hand_asks_the_ai_too(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    cinema, _ = cinema_and_supermarket(capture, ai)
    ai.refund = [(cinema, 1835)]
    entry = {
        "account": "Efectivo",
        "amount_cents": 1835,
        "date": "2026-11-05",
        "memo": "peli",
    }

    answer = api.post("/api/movements", json=entry)

    assert answer.status_code == 200
    assert answer.json()["splits"] == [refund(cinema, 1835)]
    assert answer.json()["proposal"]["basis"] == "ai"
    [question] = ai.refund_questions
    assert (question.contact, question.memo, question.time) == (None, "peli", None)


def test_not_a_refund_agrees_with_an_income_category_the_code_proposed(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    notice = "Has recibido un Bizum de 31,47  EUR de Luis Pérez M. por alquiler"
    first = capture(notice).json()["movement_id"]
    api.put(
        f"/api/movements/{first}/splits",
        json={"category": "Rentas", "asset": "Piso Ejemplo"},
    )
    ai.refund = []  # the AI never said Otros ingresos, only that it is no refund

    again = capture(notice).json()["movement_id"]

    found = movement(api, again)
    assert found["proposal"]["basis"] == "contact_memory"
    assert found["proposal"]["alternative"] is None


def test_an_alternative_whose_expense_was_deleted_is_not_offered(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    cinema, supermarket = cinema_and_supermarket(capture, ai)
    ai.refund = [(supermarket, 1835)]
    payment = bizum(capture, "18,35", "cine")

    assert api.delete(f"/api/movements/{supermarket}").status_code == 200

    found = movement(api, payment)
    assert found["splits"] == [refund(cinema, 1835)]
    assert found["proposal"]["alternative"] is None
