from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest
from conftest import CARD_PURCHASE, NOW
from fastapi.testclient import TestClient

from aiberfinance.rules.proposals import Proposal, propose_expense
from aiberfinance.store import Store

Capture = Callable[..., httpx2.Response]
MERCHANT = "SUPERMERCADO EJEMPLO ES"
FIRST_TIME = {
    "basis": "fallback",
    "reason": "No se parece a nada confirmado: va a Otros.",
    "alternative": None,
}


def at(merchant: str, amount: str = "12,40") -> str:
    """A card purchase notice at this merchant."""
    return CARD_PURCHASE.replace(MERCHANT, merchant).replace("12,40", amount)


def inbox_movement(api: TestClient, movement_id: int) -> dict[str, Any]:
    movements = api.get("/api/inbox").json()["movements"]
    return next(m for m in movements if m["id"] == movement_id)


def test_an_expense_at_a_new_merchant_is_proposed_in_otros_saying_why(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    movement = inbox_movement(api, movement_id)

    assert movement["splits"] == [
        {
            "amount_cents": 1240,
            "kind": "expense",
            "category": "Otros",
            "refund_of": None,
        }
    ]
    assert movement["proposal"] == FIRST_TIME


def test_the_next_expense_at_a_merchant_is_proposed_as_last_corrected(
    api: TestClient, capture: Capture
) -> None:
    first = capture(CARD_PURCHASE).json()["movement_id"]
    api.put(f"/api/movements/{first}/splits", json={"category": "Alimentación"})

    second = capture(at(MERCHANT, "35,00")).json()["movement_id"]

    movement = inbox_movement(api, second)
    # Pending: memory only proposes. A rule would have confirmed it.
    assert movement["status"] == "pending"
    assert movement["splits"] == [
        {
            "amount_cents": 3500,
            "kind": "expense",
            "category": "Alimentación",
            "refund_of": None,
        }
    ]
    assert movement["proposal"] == {
        "basis": "memory",
        "reason": f"La última vez en {MERCHANT} fue Alimentación.",
        "alternative": None,
    }


def test_a_correction_changes_the_memory(api: TestClient, capture: Capture) -> None:
    first = capture(CARD_PURCHASE).json()["movement_id"]
    api.put(f"/api/movements/{first}/splits", json={"category": "Alimentación"})
    second = capture(at(MERCHANT, "35,00")).json()["movement_id"]
    api.put(f"/api/movements/{second}/splits", json={"category": "Hogar"})

    third = capture(at(MERCHANT, "5,00")).json()["movement_id"]

    assert inbox_movement(api, third)["splits"][0]["category"] == "Hogar"


def test_a_plain_confirm_is_remembered_and_a_pending_expense_is_not(
    api: TestClient, capture: Capture
) -> None:
    confirmed = capture(at("BAR EJEMPLO ES")).json()["movement_id"]
    api.post(f"/api/movements/{confirmed}/confirm")
    capture(at("MODA EJEMPLO ES"))  # left pending

    bar = capture(at("BAR EJEMPLO ES", "5,00")).json()["movement_id"]
    moda = capture(at("MODA EJEMPLO ES", "5,00")).json()["movement_id"]

    assert inbox_movement(api, bar)["proposal"]["basis"] == "memory"
    assert inbox_movement(api, moda)["proposal"] == FIRST_TIME


def test_the_log_keeps_what_was_proposed_after_the_owner_corrects(
    api: TestClient, capture: Capture
) -> None:
    movement_id = capture(CARD_PURCHASE).json()["movement_id"]

    api.put(f"/api/movements/{movement_id}/splits", json={"category": "Ocio"})

    movement = api.get(f"/api/movements/{movement_id}").json()
    assert movement["splits"][0]["category"] == "Ocio"
    assert movement["proposal"] == FIRST_TIME


# Made-up merchant texts in the shapes a bank writes them; what varies between charges
# comes after the merchant's name.
@pytest.mark.parametrize(
    ("before", "now", "same"),
    [
        ("MODA EJEMPLO CIUDAD EJEMPLO ES", "MODA EJEMPLO OTRA CIUDAD ES", True),
        (
            "MUSICAEJEMPLO P00A0AAA00 Ciudad SE",
            "MUSICAEJEMPLO P11B1BBB11 Ciudad SE",
            True,
        ),
        (
            "WWW.TIENDA-EJEMPLO +10000000000 LU",
            "WWW.TIENDA-EJEMPLO ejemplo.com/bill LU",
            True,
        ),
        ("NUBE *EJEMPLO 0AB0CD CIUDAD IE", "NUBE *EJEMPLO 1EF1GH CIUDAD IE", True),
        ("Bar Ejemplo ES", "BAR EJEMPLO ES", True),
        ("BAR EJEMPLO ES", "BAR OTRO ES", False),
        ("TIENDA EJEMPLO ES", "PANADERIA EJEMPLO ES", False),
        ("PANADERIA LA ESPIGA CIUDAD ES", "PANADERIA LA ESPIGA OTRA CIUDAD ES", True),
        ("PANADERIA LA ESPIGA ES", "PANADERIA LA ROSA ES", False),
        ("BAR DE EJEMPLO ES", "BAR DE OTRO ES", False),
        ("PASARELA *STREAMING ES", "PASARELA *TIENDA ROPA ES", False),
    ],
)
def test_memory_knows_a_merchant_whose_text_varies_between_charges(
    api: TestClient, capture: Capture, before: str, now: str, same: bool
) -> None:
    earlier = capture(at(before)).json()["movement_id"]
    api.put(f"/api/movements/{earlier}/splits", json={"category": "Ocio"})

    later = capture(at(now, "5,00")).json()["movement_id"]

    category = inbox_movement(api, later)["splits"][0]["category"]
    assert category == ("Ocio" if same else "Otros")


# No operation enters an expense without a merchant yet (cash comes with the "+"
# button), so this one seeds the store and asks the proposing step directly.
def test_an_expense_without_a_merchant_is_remembered_by_its_memo(
    api: TestClient, store_path: Path
) -> None:
    store = Store(store_path)
    store.add_movement(
        account_id=3,  # Efectivo
        card_id=None,
        day=NOW.date(),
        time=None,
        amount_cents=-2000,
        source="manual",
        memo="Cena con amigos",
        category="Ocio",
        basis=None,
        status="confirmed",
        created_at=NOW,
    )

    proposed = propose_expense(
        store, merchant=None, memo="cena  con AMIGOS", cost_cents=2000, day=NOW.date()
    )
    unknown = propose_expense(
        store, merchant=None, memo="Taxi", cost_cents=2000, day=NOW.date()
    )

    assert proposed == Proposal("Ocio", "memory")
    assert unknown == Proposal("Otros", "fallback")


def test_memory_takes_the_expense_entered_last_on_the_same_day(
    api: TestClient, store_path: Path
) -> None:
    store = Store(store_path)
    for time, category in (("09:00", "Otros"), (None, "Ocio")):
        store.add_movement(
            account_id=3,  # Efectivo
            card_id=None,
            day=NOW.date(),
            time=time,
            amount_cents=-2000,
            source="manual",
            memo="Cena",
            category=category,
            basis=None,
            status="confirmed",
            created_at=NOW,
        )

    assert propose_expense(
        store, merchant=None, memo="Cena", cost_cents=2000, day=NOW.date()
    ) == Proposal("Ocio", "memory")
