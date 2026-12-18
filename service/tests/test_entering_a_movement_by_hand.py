from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient


def enter(api: TestClient, **fields: object) -> httpx2.Response:
    """Post what the "+" screen sends: a cash expense, unless told otherwise."""
    entry = {"account": "Efectivo", "amount_cents": -1240, "date": "2026-11-04"}
    return api.post("/api/movements", json=entry | fields)


def test_a_hand_entry_with_its_category_is_born_confirmed_and_counts_in_the_budget(
    api: TestClient,
) -> None:
    answer = enter(api, memo="Cena con amigos", category="Ocio")

    assert answer.status_code == 200
    movement = answer.json()
    assert movement | {"id": 0} == {
        "id": 0,
        "account": "Efectivo",
        "card": None,
        "date": "2026-11-04",
        "time": None,
        "amount_cents": -1240,
        "merchant": None,
        "contact": None,
        "memo": "Cena con amigos",
        "status": "confirmed",
        "note": None,
        "transfer": None,
        "splits": [
            {
                "amount_cents": 1240,
                "kind": "expense",
                "category": "Ocio",
                "refund_of": None,
            }
        ],
        "proposal": None,
        "refunded_cents": 0,
        "remaining_cents": 1240,
        "expected_refund_cents": None,
        "owed_cents": None,
        "reconciled": False,
        "recurring": False,
        "display_name": None,
        "notice_amount_cents": None,
    }
    detail = api.get(f"/api/movements/{movement['id']}").json()
    assert detail == movement | {"statement_line": None, "refunds": []}
    assert api.get("/api/inbox").json()["count"] == 0
    spent = api.get("/api/budget", params={"month": "2026-11"}).json()["categories"]
    assert ("Ocio", 1240) in [(c["category"], c["spent_cents"]) for c in spent]


def test_a_hand_expense_without_a_category_waits_in_the_inbox_in_otros(
    api: TestClient,
) -> None:
    answer = enter(api, memo="Fruta del mercado")

    assert answer.status_code == 200
    inbox = api.get("/api/inbox").json()
    assert [m["id"] for m in inbox["movements"]] == [answer.json()["id"]]
    assert inbox["movements"][0]["status"] == "pending"
    assert inbox["movements"][0]["splits"] == [
        {
            "amount_cents": 1240,
            "kind": "expense",
            "category": "Otros",
            "refund_of": None,
        }
    ]
    assert inbox["movements"][0]["proposal"] == {
        "basis": "fallback",
        "reason": "No se parece a nada confirmado: va a Otros.",
        "alternative": None,
    }


def test_a_hand_expense_is_proposed_what_its_memo_was_last_time(
    api: TestClient,
) -> None:
    enter(api, memo="Fruta del mercado", category="Alimentación")

    answer = enter(api, memo="fruta del mercado")

    assert answer.json()["status"] == "pending"
    assert answer.json()["splits"][0]["category"] == "Alimentación"
    assert answer.json()["proposal"]["basis"] == "memory"


def test_a_hand_income_without_a_category_waits_in_otros_ingresos(
    api: TestClient,
) -> None:
    answer = enter(api, account="CaixaBank", amount_cents=5000, memo="Regalo")

    assert answer.json()["status"] == "pending"
    assert answer.json()["account"] == "CaixaBank"
    assert answer.json()["splits"] == [
        {
            "amount_cents": 5000,
            "kind": "income",
            "category": "Otros ingresos",
            "refund_of": None,
        }
    ]


def test_a_hand_entered_memo_is_trimmed_like_any_other_text(
    api: TestClient, store_path: Path
) -> None:
    answer = enter(api, memo="  Pago   a cuenta 4000 1234 5678 9010  ")

    assert answer.json()["memo"] == "Pago a cuenta"
    assert b"4000 1234" not in store_path.read_bytes()


@pytest.mark.parametrize(
    ("fields", "detail"),
    [
        (
            {"account": "Inversiones"},
            "En Inversiones no se apunta a mano: lo que entra y sale son traspasos.",
        ),
        ({"account": "No existe"}, "No hay ninguna cuenta «No existe»."),
        ({"amount_cents": 0}, "El importe no puede ser cero."),
        ({"category": "Nómina"}, "No hay ninguna categoría de gasto «Nómina»."),
        (
            {"amount_cents": 500, "category": "Ocio"},
            "No hay ninguna categoría de ingreso «Ocio».",
        ),
    ],
)
def test_a_hand_entry_that_cannot_be_stored_is_refused_and_stores_nothing(
    api: TestClient, fields: dict[str, object], detail: str
) -> None:
    answer = enter(api, **fields)

    assert answer.status_code == 422
    assert answer.json() == {"detail": detail}
    spent = api.get("/api/budget", params={"month": "2026-11"}).json()["categories"]
    assert all(row["spent_cents"] == 0 for row in spent)
    assert api.get("/api/inbox").json()["count"] == 0
