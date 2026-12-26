"""Uploading a statement of a bank no template reads: the AI describes its layout once,
the owner sees what would be read and approves it, and the bank is known from then on."""

import re
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from conftest import FakeAI, upload
from fastapi.testclient import TestClient

from aiberfinance.ai.port import TemplateProposal

ACCOUNT_NUMBER = "ES0011112222330044445555"
# An invented bank's file: semicolons, a title row with the account, newest line first.
NOVEMBER = (
    f"Cuenta;{ACCOUNT_NUMBER}\n"
    "Fecha;Concepto;Importe;Saldo\n"
    "04/11/2026;COMPRA TIENDA EJEMPLO 1234567890;-13,85;982,15\n"
    "03/11/2026;TRANSFERENCIA DE ANA LOPEZ;22,50;996,00\n"
    "02/11/2026;RECIBO LUZ EJEMPLO;-31,50;973,50\n"
).encode()
LATER = (
    b"Fecha;Concepto;Importe;Saldo\n"
    b"05/11/2026;COMPRA OTRA TIENDA EJEMPLO;-7,40;976,25\n"
)
FILE_NAME = "movimientos.csv"
PROPOSAL = TemplateProposal(
    bank_name="Banco Ejemplo",
    columns={
        "booking_date": "Fecha",
        "text": "Concepto",
        "amount": "Importe",
        "balance": "Saldo",
    },
    date_format="%d/%m/%Y",
    decimal_mark=",",
    newest_first=True,
)
NEW_ACCOUNT = {
    "name": "Banco Ejemplo",
    "start_date": "2026-11-02",
    "opening_balance_cents": 100500,
}


def review(api: TestClient, ai: FakeAI, content: bytes = NOVEMBER) -> dict[str, Any]:
    ai.template = PROPOSAL
    (file,) = upload(api, (FILE_NAME, content)).json()["files"]
    assert isinstance(file, dict)
    return file


def accept(api: TestClient, preview_id: int, body: dict[str, Any]) -> Any:
    return api.post(f"/api/statements/previews/{preview_id}/accept", json=body)


def counts(store_path: Path) -> tuple[int, ...]:
    """Templates, accounts, statements, lines and movements in the store."""
    with closing(sqlite3.connect(store_path)) as connection:
        return tuple(
            connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            for table in (
                "statement_template",
                "account",
                "statement",
                "statement_line",
                "movement",
            )
        )


def test_an_unknown_file_answers_with_its_preview_and_a_suggested_account_and_stores_nothing(
    api: TestClient, ai: FakeAI, store_path: Path
) -> None:
    before = counts(store_path)

    file = review(api, ai)

    assert file == {
        "file_name": FILE_NAME,
        "outcome": "needs_review",
        "preview_id": file["preview_id"],
        "lines_read": 3,
        "lines": [
            {
                "date": "2026-11-02",
                "text": "RECIBO LUZ EJEMPLO",
                "amount_cents": -3150,
                "balance_cents": 97350,
            },
            {
                "date": "2026-11-03",
                "text": "TRANSFERENCIA DE ANA LOPEZ",
                "amount_cents": 2250,
                "balance_cents": 99600,
            },
            {
                "date": "2026-11-04",
                "text": "COMPRA TIENDA EJEMPLO",
                "amount_cents": -1385,
                "balance_cents": 98215,
            },
        ],
        "suggested_account": NEW_ACCOUNT,
        "steps": file["steps"],
    }
    assert counts(store_path) == before


def test_what_reaches_the_ai_holds_no_number_of_more_than_four_digits(
    api: TestClient, ai: FakeAI
) -> None:
    review(api, ai)

    (question,) = ai.template_questions
    assert question.kind == "csv"
    cells = [cell for row in question.rows for cell in row]
    assert "Concepto" in cells
    for cell in cells:
        assert not re.search(r"\d{5}", cell), cell
    assert ACCOUNT_NUMBER not in "".join(cells)


def test_with_the_ai_not_answering_the_format_is_not_known_and_nothing_is_stored(
    api: TestClient, ai: FakeAI, store_path: Path
) -> None:
    before = counts(store_path)

    for ai.template, ai.fails in ((None, False), (PROPOSAL, True)):
        (file,) = upload(api, (FILE_NAME, NOVEMBER)).json()["files"]
        assert file["outcome"] == "refused"
        assert file["detail"] == (
            "No se reconoce este fichero como un extracto de un banco conocido."
        )

    assert counts(store_path) == before


def test_a_template_that_does_not_read_the_file_is_not_offered(
    api: TestClient, ai: FakeAI
) -> None:
    ai.template = TemplateProposal(
        **{**PROPOSAL.__dict__, "columns": {**PROPOSAL.columns, "amount": "Total"}}
    )

    (file,) = upload(api, (FILE_NAME, NOVEMBER)).json()["files"]

    assert file["outcome"] == "refused"


def test_a_file_that_is_no_table_is_not_put_to_the_ai(
    api: TestClient, ai: FakeAI
) -> None:
    upload(api, ("notes.txt", b"Lista de la compra"), ("empty.csv", b""))

    assert ai.template_questions == []


def test_accepting_with_a_new_account_creates_it_and_imports_the_lines(
    api: TestClient, ai: FakeAI
) -> None:
    preview = review(api, ai)

    answer = accept(api, preview["preview_id"], {"new_account": NEW_ACCOUNT})

    assert answer.status_code == 200
    (imported,) = answer.json()["files"]
    assert imported["outcome"] == "imported"
    assert (imported["lines_read"], len(imported["movements_created"])) == (3, 3)
    accounts = api.get("/api/accounts").json()["accounts"]
    assert ("Banco Ejemplo", "bank") in [(a["name"], a["kind"]) for a in accounts]
    assert api.get("/api/statements").json()["statements"][0]["account"] == (
        "Banco Ejemplo"
    )
    # Read with no bank-specific code: money out is a merchant, money in a memo.
    by_text = {
        m["merchant"] or m["memo"]: m for m in api.get("/api/inbox").json()["movements"]
    }
    assert by_text["COMPRA TIENDA EJEMPLO"]["amount_cents"] == -1385
    assert by_text["TRANSFERENCIA DE ANA LOPEZ"]["amount_cents"] == 2250


def test_the_next_file_of_that_bank_is_recognised_without_the_ai(
    api: TestClient, ai: FakeAI
) -> None:
    preview = review(api, ai)
    accept(api, preview["preview_id"], {"new_account": NEW_ACCOUNT})
    asked = len(ai.template_questions)

    (file,) = upload(api, (FILE_NAME, LATER)).json()["files"]

    assert file["outcome"] == "imported"
    assert file["summary"].startswith("Subido movimientos.csv a Banco Ejemplo")
    assert len(ai.template_questions) == asked


def test_accepting_into_an_existing_account_uses_that_account_and_creates_none(
    api: TestClient, ai: FakeAI, store_path: Path
) -> None:
    preview = review(api, ai)
    accounts = counts(store_path)[1]

    answer = accept(api, preview["preview_id"], {"account": "CaixaBank"})

    (imported,) = answer.json()["files"]
    assert imported["outcome"] == "imported"
    assert imported["summary"].startswith(f"Subido {FILE_NAME} a CaixaBank")
    assert counts(store_path)[1] == accounts


def test_a_preview_is_accepted_once_and_an_unknown_one_is_refused(
    api: TestClient, ai: FakeAI
) -> None:
    preview = review(api, ai)
    accept(api, preview["preview_id"], {"new_account": NEW_ACCOUNT})

    again = accept(api, preview["preview_id"], {"new_account": NEW_ACCOUNT})

    assert again.status_code == 404
    assert again.json()["detail"] == (
        "Ese extracto ya no está pendiente de aprobar: súbelo otra vez."
    )


def test_an_account_that_cannot_take_the_file_is_refused_and_the_preview_stays(
    api: TestClient, ai: FakeAI, store_path: Path
) -> None:
    preview = review(api, ai)
    before = counts(store_path)
    id_ = preview["preview_id"]

    taken = accept(api, id_, {"new_account": {**NEW_ACCOUNT, "name": "Openbank"}})
    cash = accept(api, id_, {"account": "Efectivo"})
    missing = accept(api, id_, {"account": "No existe"})
    both = accept(api, id_, {"account": "CaixaBank", "new_account": NEW_ACCOUNT})
    neither = accept(api, id_, {})

    assert [a.status_code for a in (taken, cash, missing, both, neither)] == [
        409,
        409,
        409,
        422,
        422,
    ]
    assert counts(store_path) == before
    assert accept(api, id_, {"new_account": NEW_ACCOUNT}).status_code == 200
