"""A line that joins no recorded movement creates one, source statement, classified as a
notice would be. The Openbank account's line shapes are read by code for that bank."""

import sqlite3
from pathlib import Path
from typing import Any

from conftest import (
    OPENBANK_CARD_NUMBER,
    FakeAI,
    card_purchase_line,
    openbank_account_file,
    upload,
)
from fastapi.testclient import TestClient
from test_capturing_a_notice import assert_nowhere
from test_managing_expense_rules import add_rule
from test_proposing_an_incoming_payment import Capture

from aiberfinance.ai import ExpenseQuestion, RefundQuestion

# Lines dated 04/11/2026, made up in the shapes Openbank writes them.
DIRECT_DEBIT = (
    "RECIBO SEGUROS EJEMPLO S.A. Nº RECIBO 0000111122 REF. MANDATO ES00ZZZ98765432A"
)
BIZUM_SENT = "BIZUM A FAVOR DE ANA L G CONCEPTO: Regalo cumple"
BIZUM_RECEIVED = "BIZUM DE LUIS M P CONCEPTO Entradas cine"
TRANSFER_RECEIVED = "TRANSFERENCIA DE LOPEZ GARCIA ANA, CONCEPTO Pago IBI Pag"
TRANSFER_MADE = "TRANSFERENCIA INMEDIATA A FAVOR DE Ana López García CONCEPTO ahorro"
BIZUM_PURCHASE = "COMPRA BIZUM TIENDA EJEMPLO 2026-11-02 PEDIDO 4455667788"


def line(text: str, amount: str, balance: str = "1.023,41") -> tuple[str, ...]:
    return ("05/11/2026", "04/11/2026", text, amount, balance)


def created(api: TestClient, *lines: tuple[str, ...]) -> list[dict[str, Any]]:
    """Upload the lines; the movements created, read through the API, oldest line first."""
    (imported,) = upload(api, ("extracto.xls", openbank_account_file(*lines))).json()[
        "files"
    ]
    assert imported["outcome"] == "imported", imported
    return [
        api.get(f"/api/movements/{m}").json() for m in imported["movements_created"]
    ]


def test_a_direct_debit_with_no_notice_becomes_a_pending_expense_in_the_inbox(
    api: TestClient, ai: FakeAI
) -> None:
    ai.answer = "Suscripciones"

    (movement,) = created(api, line(DIRECT_DEBIT, "-48,37"))

    assert {k: movement[k] for k in ("account", "card", "date", "amount_cents")} == {
        "account": "Openbank",
        "card": None,
        "date": "2026-11-04",
        "amount_cents": -4837,
    }
    assert (movement["merchant"], movement["contact"], movement["memo"]) == (
        "SEGUROS EJEMPLO S.A.",
        None,
        None,
    )
    assert movement["status"] == "pending"
    assert movement["splits"][0]["category"] == "Suscripciones"
    assert movement["proposal"]["basis"] == "ai"
    inbox = api.get("/api/inbox").json()["movements"]
    assert [m["id"] for m in inbox] == [movement["id"]]


def test_a_direct_debit_an_expense_rule_matches_is_confirmed_by_it(
    api: TestClient,
) -> None:
    add_rule(api, "SEGUROS EJEMPLO", "Hogar")

    (movement,) = created(api, line(DIRECT_DEBIT, "-48,37"))

    assert movement["status"] == "confirmed"
    assert movement["splits"][0]["category"] == "Hogar"
    assert api.get("/api/inbox").json()["count"] == 0


def test_a_card_purchase_is_dated_on_the_day_its_text_carries_and_paid_by_its_card(
    api: TestClient,
) -> None:
    purchase = card_purchase_line("01/11/2026", "LIBRERIA EJEMPLO", "-17,93", "9,00")

    (movement,) = created(api, purchase)

    assert purchase[1] == "03/11/2026"  # its value date
    assert movement["date"] == "2026-11-01"
    assert movement["merchant"] == "LIBRERIA EJEMPLO"
    assert movement["card"] == "Tarjeta de débito"


def test_a_sent_bizum_keeps_its_contact_and_memo(api: TestClient) -> None:
    (movement,) = created(api, line(BIZUM_SENT, "-30,15"))

    assert (movement["merchant"], movement["contact"], movement["memo"]) == (
        None,
        "ANA L G",
        "Regalo cumple",
    )
    assert movement["amount_cents"] == -3015


def test_a_received_bizum_enters_the_incoming_payment_order(
    api: TestClient, ai: FakeAI
) -> None:
    (movement,) = created(api, line(BIZUM_RECEIVED, "21,40"))

    assert (movement["contact"], movement["memo"]) == ("LUIS M P", "Entradas cine")
    assert movement["splits"] == [
        {
            "amount_cents": 2140,
            "kind": "income",
            "category": "Otros ingresos",
            "refund_of": None,
        }
    ]
    # Asked as an incoming payment is: who sent it and what for.
    assert [(q.contact, q.memo) for q in ai.refund_questions] == [
        ("LUIS M P", "Entradas cine")
    ]


def test_transfers_keep_who_and_what_for_without_the_banks_repeated_tail(
    api: TestClient,
) -> None:
    received, made = created(
        api,
        line(TRANSFER_MADE, "-120,35", "903,06"),
        line(TRANSFER_RECEIVED, "201,17", "1.023,41"),
    )

    assert (received["contact"], received["memo"]) == ("LOPEZ GARCIA ANA", "Pago IBI")
    assert (made["contact"], made["memo"]) == ("Ana López García", "ahorro")
    assert made["amount_cents"] == -12035


def test_a_bizum_purchase_takes_its_merchant_and_its_day(api: TestClient) -> None:
    (movement,) = created(api, line(BIZUM_PURCHASE, "-63,08"))

    assert (movement["merchant"], movement["date"]) == ("TIENDA EJEMPLO", "2026-11-02")


def test_a_line_of_an_unknown_shape_takes_its_whole_text_and_its_value_date(
    api: TestClient,
) -> None:
    unknown = line("CARGO POR SERVICIO EJEMPLO", "-2,95")

    (movement,) = created(api, unknown)

    assert (movement["merchant"], movement["date"]) == (
        "CARGO POR SERVICIO EJEMPLO",
        "2026-11-04",
    )


def test_a_movement_whose_notice_never_arrived_is_created_once(
    api: TestClient, ai: FakeAI
) -> None:
    lost = card_purchase_line("01/11/2026", "FARMACIA EJEMPLO", "-8,45", "9,00")
    created(api, lost)

    (again,) = upload(api, ("extracto.xls", openbank_account_file(lost))).json()[
        "files"
    ]

    assert again["movements_created"] == []
    assert api.get("/api/inbox").json()["count"] == 1
    assert len(ai.questions) == 1  # asked for the new line only, and once


def test_the_summary_counts_the_new_movements_and_undo_removes_them(
    api: TestClient,
) -> None:
    file = openbank_account_file(
        line(BIZUM_SENT, "-30,15", "969,85"), line(DIRECT_DEBIT, "-48,37")
    )
    (imported,) = upload(api, ("extracto.xls", file)).json()["files"]

    undone = api.post(f"/api/changes/{imported['change_id']}/undo")

    assert imported["summary"] == (
        "Subido extracto.xls a Openbank: 2 líneas leídas, 0 juntadas y "
        "2 movimientos nuevos."
    )
    assert len(imported["movements_created"]) == 2
    assert undone.status_code == 200
    assert api.get("/api/inbox").json()["count"] == 0
    for movement_id in imported["movements_created"]:
        assert api.get(f"/api/movements/{movement_id}").status_code == 404


def test_no_card_number_mandate_or_tax_id_of_a_line_is_stored_or_answered(
    api: TestClient, store_path: Path
) -> None:
    lines = (
        line(DIRECT_DEBIT, "-48,37", "951,63"),
        line("TRANSFERENCIA DE LOPEZ GARCIA ANA 12345678Z, CONCEPTO Cena", "9,99"),
        card_purchase_line("01/11/2026", "LIBRERIA EJEMPLO", "-17,93", "941,64"),
    )
    answers = [
        upload(api, ("extracto.xls", openbank_account_file(*reversed(lines)))),
        api.get("/api/inbox"),
    ]

    assert answers[0].json()["files"][0]["outcome"] == "imported"
    for number in (
        OPENBANK_CARD_NUMBER,
        OPENBANK_CARD_NUMBER[:8],
        "98765432",
        "12345678Z",
    ):
        assert_nowhere(number, answers, store_path)


def test_undoing_an_upload_puts_back_a_payment_its_new_expenses_each_searched_again(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    # The AI takes every payment for the refund of the latest expense it is shown.
    ai.propose_refund = lambda question: (  # type: ignore[method-assign]
        [(question.expenses[0].id, question.amount_cents)] if question.expenses else []
    )
    payment = capture(
        "Has recibido un Bizum de 9,87  EUR de Luis Pérez M. por Cena"
    ).json()["movement_id"]
    before = api.get(f"/api/movements/{payment}").json()
    newer = (
        "05/11/2026",
        "05/11/2026",
        "COMPRA BIZUM TIENDA EJEMPLO 2026-11-05 PEDIDO 1",
    )
    (imported,) = upload(
        api,
        (
            "extracto.xls",
            openbank_account_file(
                (*newer, "-21,13", "978,87"), line(DIRECT_DEBIT, "-48,37")
            ),
        ),
    ).json()["files"]
    assert (
        api.get(f"/api/movements/{payment}").json()["splits"][0]["refund_of"]
        == (imported["movements_created"][1])
    )

    assert api.post(f"/api/changes/{imported['change_id']}/undo").status_code == 200

    assert api.get(f"/api/movements/{payment}").json() == before


def test_a_payment_line_can_pay_back_an_expense_line_of_the_same_file(
    api: TestClient, ai: FakeAI
) -> None:
    # The AI takes every payment for the refund of the latest expense it is shown.
    ai.propose_refund = lambda question: (  # type: ignore[method-assign]
        [(question.expenses[0].id, question.amount_cents)] if question.expenses else []
    )
    bizum = (
        "05/11/2026",
        "05/11/2026",
        "BIZUM DE LUIS M P CONCEPTO Mitad",
        "3,61",
        "4,47",
    )
    expense, payment = created(
        api, bizum, line("CARGO POR SERVICIO EJEMPLO", "-7,25", "0,86")
    )

    assert [s["refund_of"] for s in payment["splits"]] == [expense["id"]]


def test_the_ai_is_never_waited_for_while_the_upload_holds_the_store(
    api: TestClient, ai: FakeAI, store_path: Path
) -> None:
    # Whenever the AI is asked, a capture could write: it is not refused as locked.
    free: list[bool] = []

    def store_free() -> None:
        other = sqlite3.connect(store_path, timeout=0)
        try:
            other.execute("BEGIN IMMEDIATE")  # what a capture's write does first
            free.append(True)
        except sqlite3.OperationalError:
            free.append(False)
        finally:
            other.close()

    def classify(question: ExpenseQuestion) -> str:
        store_free()
        return "Hogar"

    def refund(question: RefundQuestion) -> list[tuple[int, int]]:
        store_free()
        return []

    ai.classify_expense = classify  # type: ignore[method-assign]
    ai.propose_refund = refund  # type: ignore[method-assign]

    debit, bizum = created(
        api,
        line(BIZUM_RECEIVED, "21,40", "1.002,47"),
        line(DIRECT_DEBIT, "-48,37", "981,07"),
    )

    assert free == [True, True]  # asked once for each new line, the store free
    assert debit["splits"][0]["category"] == "Hogar"
    assert bizum["proposal"]["basis"] == "ai"
