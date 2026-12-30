"""Some banks do not let the owner choose the dates of a download: what they booked before
the start date is left out and told, and is loaded only when asked for."""

import base64
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    OPENBANK_CARD_NUMBER,
    FakeAI,
    demo_app,
    openbank_account_file,
    upload,
)
from fastapi.testclient import TestClient
from openbank_card_files import openbank_card_file
from test_uploading_a_statement_of_an_unknown_format import (
    FILE_NAME as UNKNOWN_FILE_NAME,
)
from test_uploading_a_statement_of_an_unknown_format import (
    NOVEMBER as UNKNOWN_FORMAT,
)
from test_uploading_a_statement_of_an_unknown_format import (
    PROPOSAL,
    accept,
)

# The demo's accounts and cards start on 01/11/2026. Newest first, the balances chain.
FIRST_DAY = (
    "01/11/2026",
    "01/11/2026",
    "CARGO POR SERVICIO EJEMPLO",
    "-10,13",
    "1.477,47",
)
LATE = (  # bought on 31 October, booked on 2 November
    "02/11/2026",
    "02/11/2026",
    f"Apple pay: COMPRA EN TIENDA EJEMPLO, CON LA TARJETA : {OPENBANK_CARD_NUMBER} EL 2026-10-31",
    "-12,40",
    "1.465,07",
)
OCTOBER = (
    ("31/10/2026", "31/10/2026", "CARGO LIBRERIA EJEMPLO", "-7,31", "1.487,60"),
    ("20/09/2026", "20/09/2026", "CARGO FERRETERIA EJEMPLO", "-5,09", "1.494,91"),
)
REACHES_DECEMBER = "06/12/2026 9:30h"
WANTED = openbank_account_file(LATE, FIRST_DAY, downloaded=REACHES_DECEMBER)
WHOLE = openbank_account_file(LATE, FIRST_DAY, *OCTOBER, downloaded=REACHES_DECEMBER)
OLD = openbank_account_file(*OCTOBER)


def uploaded(api: TestClient, content: bytes) -> dict[str, Any]:
    (file,) = upload(api, ("extracto.xls", content)).json()["files"]
    return dict(file)


def with_what_came_before(api: TestClient, content: bytes) -> dict[str, Any]:
    file = {
        "name": "extracto.xls",
        "content": base64.b64encode(content).decode(),
        "load_before_start": True,
    }
    answer = api.post("/api/statements", json={"files": [file]})
    assert answer.status_code == 200, answer.text
    (loaded,) = answer.json()["files"]
    return dict(loaded)


def test_lines_booked_before_the_start_date_are_left_out_and_told(
    api: TestClient, ai: FakeAI
) -> None:
    file = uploaded(api, WHOLE)

    assert file["summary"] == (
        "Subido extracto.xls a Openbank: 4 líneas leídas, 0 juntadas y 2 movimientos "
        "nuevos. 2 líneas anteriores al 1 de noviembre de 2026, descartadas."
    )
    assert file["steps"]["before_start"] == {"lines": 2, "start_date": "2026-11-01"}
    assert (file["steps"]["lines_read"], file["steps"]["lines_new"]) == (4, 2)
    assert file["lines_already_uploaded"] == 0
    assert api.get("/api/movements", params={"month": "2026-09"}).json() == []
    asked = {question.merchant for question in ai.questions}
    assert asked == {"TIENDA EJEMPLO", "CARGO POR SERVICIO EJEMPLO"}


def test_a_late_purchase_of_before_the_start_date_is_kept(api: TestClient) -> None:
    uploaded(api, WHOLE)

    october = api.get("/api/movements", params={"month": "2026-10"}).json()
    assert [(m["date"], m["amount_cents"]) for m in october] == [("2026-10-31", -1240)]


def test_a_file_that_leaves_nothing_out_says_nothing_of_it(api: TestClient) -> None:
    file = uploaded(api, WANTED)

    assert "descartada" not in file["summary"]
    assert file["steps"]["before_start"] is None


def test_the_month_squares_as_if_the_file_had_started_on_the_start_date(
    tmp_path: Path,
) -> None:
    answers = []
    for name, content in (("wanted.db", WANTED), ("whole.db", WHOLE)):
        with TestClient(demo_app(tmp_path / name)) as api:
            uploaded(api, content)
            answers.append(
                api.get("/api/reconciliation", params={"month": "2026-11"}).json()
            )

    wanted, whole = answers
    (openbank,) = (a for a in whole["accounts"] if a["account"] == "Openbank")
    assert openbank["squared"] is True
    assert whole == wanted


def test_a_credit_cards_file_is_cut_at_the_cards_start_date(api: TestClient) -> None:
    # On its own day, so that the account's is not the one that counts.
    (card,) = (
        card
        for account in api.get("/api/accounts").json()["accounts"]
        for card in account["cards"]
        if card["kind"] == "credit"
    )
    assert api.patch(
        f"/api/cards/{card['id']}", json={"start_date": "2026-11-03"}
    ).is_success
    file = uploaded(
        api,
        openbank_card_file(
            ("03-11-2026", "13:45", "FARMACIA EJEMPLO", "-7,35"),
            ("02-11-2026", "10:15", "SUPERMERCADO EJEM", "-11,10"),
            total="-18,45",
            available="372,65",
            downloaded="06/12/2026 09:30h",
        ),
    )

    assert file["summary"].endswith(
        "1 movimiento nuevo. 1 línea anterior al 3 de noviembre de 2026, descartada."
    )
    (squared,) = api.get("/api/reconciliation", params={"month": "2026-11"}).json()[
        "cards"
    ]
    assert squared["lines_sum_the_file_total"] is True
    assert squared["squared"] is True


@pytest.mark.parametrize(
    ("lines", "why"),
    [
        (OCTOBER, "Las 2 líneas del fichero son anteriores"),
        (OCTOBER[:1], "La única línea del fichero es anterior"),
    ],
)
def test_a_file_with_nothing_from_the_start_date_on_changes_nothing_and_says_why(
    api: TestClient, ai: FakeAI, lines: tuple[tuple[str, ...], ...], why: str
) -> None:
    changes = api.get("/api/changes").json()

    file = uploaded(api, openbank_account_file(*lines))

    assert file["outcome"] == "refused"
    assert file["detail"] == (
        f"{why} al 1 de noviembre de 2026, el día de arranque de Openbank: no se ha "
        "subido nada."
    )
    assert file["steps"]["before_start"]["lines"] == len(lines)
    assert api.get("/api/statements").json()["statements"] == []
    assert api.get("/api/changes").json() == changes
    assert ai.questions == []


@pytest.mark.parametrize("content", [WHOLE, OLD])
def test_what_came_before_is_loaded_on_purpose_after_being_left_out(
    api: TestClient, content: bytes
) -> None:
    balances = api.get("/api/accounts").json()
    uploaded(api, content)
    after_upload = api.get("/api/accounts").json()

    file = with_what_came_before(api, content)

    assert file["outcome"] == "imported"
    assert len(file["movements_created"]) == 2
    assert "descartada" not in file["summary"]
    assert file["warning"] is None
    september = api.get("/api/movements", params={"month": "2026-09"}).json()
    assert [m["amount_cents"] for m in september] == [-509]
    # History moves no balance.
    assert api.get("/api/accounts").json() == after_upload
    if content is OLD:
        assert after_upload == balances


def test_the_same_file_again_adds_nothing(api: TestClient) -> None:
    uploaded(api, WHOLE)
    again = uploaded(api, WHOLE)
    assert again["movements_created"] == []
    assert (again["lines_already_uploaded"], again["steps"]["lines_new"]) == (2, 0)

    with_what_came_before(api, WHOLE)
    loaded_again = with_what_came_before(api, WHOLE)
    assert loaded_again["movements_created"] == []
    assert loaded_again["lines_already_uploaded"] == 4


def test_a_new_bank_file_sent_to_load_what_came_before_loads_it_once_approved(
    api: TestClient, ai: FakeAI
) -> None:
    ai.template = PROPOSAL
    (preview,) = upload(
        api, (UNKNOWN_FILE_NAME, UNKNOWN_FORMAT), load_before_start=True
    ).json()["files"]
    new = {"name": "Banco Ejemplo", "start_date": "2026-11-05"}

    (file,) = accept(api, preview["preview_id"], {"new_account": new}).json()["files"]

    assert file["outcome"] == "imported"
    assert len(file["movements_created"]) == 3


def test_a_new_bank_file_approved_for_an_account_is_cut_at_its_start_date(
    api: TestClient, ai: FakeAI
) -> None:
    ai.template = PROPOSAL
    (preview,) = upload(api, (UNKNOWN_FILE_NAME, UNKNOWN_FORMAT)).json()["files"]
    new = {"name": "Banco Ejemplo", "start_date": "2026-11-05"}

    (file,) = accept(api, preview["preview_id"], {"new_account": new}).json()["files"]

    assert file["outcome"] == "refused"
    assert file["steps"]["before_start"] == {"lines": 3, "start_date": "2026-11-05"}
