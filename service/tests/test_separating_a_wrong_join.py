"""Separating a wrong join: the movement gets back what it was before its statement line
joined it, and the line becomes a movement of its own, classified as a notice's."""

import sqlite3
from pathlib import Path

from conftest import FakeAI, card_purchase_line
from fastapi.testclient import TestClient
from test_correcting_the_amount_when_a_line_joins import (
    TIPPED,
    captured,
    spent,
    uploaded,
)
from test_joining_a_line_with_its_movement import Capture

from aiberfinance.ai.port import ExpenseQuestion


def test_separating_a_corrected_join_gives_back_the_notice_amount_and_makes_the_line_a_movement(
    api: TestClient, capture: Capture
) -> None:
    purchase = captured(api, capture)
    category = api.get(f"/api/movements/{purchase}").json()["splits"][0]["category"]
    assert api.post(f"/api/movements/{purchase}/confirm").status_code == 200
    uploaded(api, TIPPED)
    joined = spent(api, category)

    answer = api.post(f"/api/movements/{purchase}/unjoin")

    assert answer.status_code == 200
    separated = answer.json()
    assert separated["summary"].startswith("Separada la línea del extracto de ")
    movement = api.get(f"/api/movements/{purchase}").json()
    assert movement["amount_cents"] == -1240
    assert movement["notice_amount_cents"] is None
    assert [s["amount_cents"] for s in movement["splits"]] == [1240]
    assert movement["reconciled"] is False
    line = api.get(f"/api/movements/{separated['movement_created']}").json()
    assert {k: line[k] for k in ("date", "amount_cents", "merchant", "reconciled")} == {
        "date": "2026-11-03",
        "amount_cents": -1447,
        "merchant": "SUPERMERCADO EJEMPLO",
        "reconciled": True,
    }
    # The purchase counts its notice amount again; the line's movement, in Otros, its own.
    assert line["splits"][0]["category"] == category == "Otros"
    assert spent(api, category) == joined - 1447 + 1240 + 1447


def test_separating_a_hand_entry_gives_back_its_date_and_texts(
    api: TestClient,
) -> None:
    entered = api.post(
        "/api/movements",
        json={"account": "Openbank", "amount_cents": -1240, "date": "2026-11-05"},
    ).json()["id"]
    line = card_purchase_line("03/11/2026", "SUPERMERCADO EJEMPLO", "-12,40", "987,60")
    uploaded(api, line)
    assert api.get(f"/api/movements/{entered}").json()["date"] == "2026-11-03"

    assert api.post(f"/api/movements/{entered}/unjoin").status_code == 200

    movement = api.get(f"/api/movements/{entered}").json()
    assert (movement["date"], movement["merchant"]) == ("2026-11-05", None)
    assert movement["amount_cents"] == -1240


def test_separating_is_undone(api: TestClient, capture: Capture) -> None:
    purchase = captured(api, capture)
    uploaded(api, TIPPED)
    separated = api.post(f"/api/movements/{purchase}/unjoin").json()

    assert api.post(f"/api/changes/{separated['change_id']}/undo").status_code == 200

    movement = api.get(f"/api/movements/{purchase}").json()
    assert (movement["amount_cents"], movement["notice_amount_cents"]) == (-1447, -1240)
    assert movement["reconciled"] is True
    gone = api.get(f"/api/movements/{separated['movement_created']}")
    assert gone.status_code == 404


def test_a_movement_no_line_joined_is_not_separated(
    api: TestClient, capture: Capture
) -> None:
    purchase = captured(api, capture)

    answer = api.post(f"/api/movements/{purchase}/unjoin")

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "Ese movimiento no está juntado con ninguna línea del extracto."
    }
    assert api.post("/api/movements/999/unjoin").status_code == 404


def test_the_ai_is_never_waited_for_while_separating_holds_the_store(
    api: TestClient, capture: Capture, ai: FakeAI, store_path: Path
) -> None:
    purchase = captured(api, capture)
    uploaded(api, TIPPED)
    free: list[bool] = []

    def classify(question: ExpenseQuestion) -> str:
        other = sqlite3.connect(store_path, timeout=0)
        try:
            other.execute("BEGIN IMMEDIATE")  # what a capture's write does first
            free.append(True)
        except sqlite3.OperationalError:
            free.append(False)
        finally:
            other.close()
        return "Hogar"

    ai.classify_expense = classify  # type: ignore[method-assign]

    separated = api.post(f"/api/movements/{purchase}/unjoin").json()

    assert free == [True]
    line = api.get(f"/api/movements/{separated['movement_created']}").json()
    assert line["splits"][0]["category"] == "Hogar"
