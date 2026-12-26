"""Uploading an Openbank account statement: the file is recognised by itself, and each
line is kept once, trimmed, in the store's one Openbank bank account."""

from pathlib import Path

from conftest import (
    DEMO_STARTUP_DATA,
    NOW,
    OPENBANK_ACCOUNT_NUMBER,
    OPENBANK_CARD_NUMBER,
    card_purchase_line,
    openbank_account_file,
    upload,
)
from fastapi.testclient import TestClient
from stored_text import assert_nowhere

from aiberfinance.api import create_app

# Newest first, each balance the one before plus its amount, as the bank writes them.
BIZUM = (
    "04/11/2026",
    "03/11/2026",
    "BIZUM DE ANA L G CONCEPTO Cena",
    "25,00",
    "1.175,30",
)
DIRECT_DEBIT = (
    "04/11/2026",
    "04/11/2026",
    "RECIBO SEGUROS EJEMPLO S.A. Nº RECIBO 0000111122 REF. MANDATO ES00ZZZ98765432A",
    "-1.087,30",
    "1.150,30",
)
PURCHASE = card_purchase_line("01/11/2026", "TIENDA EJEMPLO", "-12,40", "2.237,60")
NOVEMBER = openbank_account_file(BIZUM, DIRECT_DEBIT, PURCHASE)
FILE_NAME = "Movimientos_Cuentas_OpenBank.xls"
SUMMARY = (
    "Subido Movimientos_Cuentas_OpenBank.xls a Openbank: 3 líneas leídas, "
    "0 juntadas y 3 movimientos nuevos."
)


def test_an_openbank_account_file_is_imported_with_a_summary_of_its_lines(
    api: TestClient,
) -> None:
    answer = upload(api, (FILE_NAME, NOVEMBER))

    assert answer.status_code == 200
    (imported,) = answer.json()["files"]
    assert imported == {
        "file_name": FILE_NAME,
        "outcome": "imported",
        "change_id": imported["change_id"],
        "summary": SUMMARY,
        "lines_read": 3,
        "lines_already_uploaded": 0,
        "lines_joined": 0,
        "movements_created": imported["movements_created"],
        "lines_corrected": 0,
        "categories_changed": imported["categories_changed"],
        "warning": None,
        "recurring_missed": [],
        "recurring_changed": [],
        "repeat_suggestions": [],
        "firm_surpluses": [],
        "steps": imported["steps"],
    }
    assert len(imported["movements_created"]) == 3
    assert api.get("/api/changes").json()["changes"][0]["summary"] == SUMMARY


def test_the_uploaded_files_are_listed_with_their_account_and_the_day_they_cover(
    api: TestClient,
) -> None:
    upload(api, (FILE_NAME, NOVEMBER))
    upload(api, ("later.xls", openbank_account_file(downloaded="06/11/2026 8:05h")))

    statements = api.get("/api/statements").json()["statements"]

    assert [{k: s[k] for k in s if k != "id"} for s in statements] == [
        {
            "file_name": "later.xls",
            "account": "Openbank",
            "covers_until": "2026-11-06",
            "uploaded_at": "2026-11-05 13:00",
        },
        {
            "file_name": FILE_NAME,
            "account": "Openbank",
            "covers_until": "2026-11-05",
            "uploaded_at": "2026-11-05 13:00",
        },
    ]


def test_uploading_the_same_file_again_adds_no_line(api: TestClient) -> None:
    upload(api, (FILE_NAME, NOVEMBER))

    (again,) = upload(api, (FILE_NAME, NOVEMBER)).json()["files"]

    assert again["summary"] == (
        "Subido Movimientos_Cuentas_OpenBank.xls a Openbank: 3 líneas leídas, "
        "3 ya subidas, 0 juntadas y 0 movimientos nuevos."
    )
    assert counts(again) == (3, 3, 0, 0)


def test_an_overlapping_download_adds_only_its_new_lines(api: TestClient) -> None:
    upload(api, ("first.xls", NOVEMBER))
    newer = ("05/11/2026", "05/11/2026", "BIZUM A FAVOR DE LUIS M P CONCEPTO Regalo")

    (overlapping,) = upload(
        api,
        (
            "second.xls",
            openbank_account_file((*newer, "-31,70", "1.143,60"), BIZUM, DIRECT_DEBIT),
        ),
    ).json()["files"]

    assert counts(overlapping) == (3, 2, 0, 1)


def test_two_identical_lines_of_one_file_are_both_kept_once(api: TestClient) -> None:
    # A charge, its cancellation and the same charge again leave two lines with the
    # same dates, text, amount and balance.
    charge = (
        "03/11/2026",
        "03/11/2026",
        "COMPRA BIZUM TIENDA EJEMPLO",
        "-5,00",
        "95,00",
    )
    cancelled = (
        "03/11/2026",
        "03/11/2026",
        "COMPRA BIZUM TIENDA EJEMPLO",
        "5,00",
        "100,00",
    )
    twice = openbank_account_file(charge, cancelled, charge)

    (first,) = upload(api, ("twice.xls", twice)).json()["files"]
    (again,) = upload(api, ("twice.xls", twice)).json()["files"]

    assert counts(first) == (3, 0, 0, 3)
    assert counts(again) == (3, 3, 0, 0)


def test_several_files_are_answered_one_by_one(api: TestClient) -> None:
    answer = upload(
        api,
        (FILE_NAME, NOVEMBER),
        ("notes.txt", b"Lista de la compra"),
        ("empty.xls", b""),
    )

    assert answer.status_code == 200
    assert [(f["file_name"], f["outcome"]) for f in answer.json()["files"]] == [
        (FILE_NAME, "imported"),
        ("notes.txt", "refused"),
        ("empty.xls", "refused"),
    ]
    assert answer.json()["files"][1]["detail"] == (
        "No se reconoce este fichero como un extracto de un banco conocido."
    )
    assert len(api.get("/api/statements").json()["statements"]) == 1


def test_a_line_that_cannot_be_read_refuses_its_whole_file(api: TestClient) -> None:
    broken = (
        "04/11/2026",
        "04/11/2026",
        "COMPRA BIZUM TIENDA EJEMPLO",
        "cinco",
        "1,37",
    )

    (refused,) = upload(api, (FILE_NAME, openbank_account_file(BIZUM, broken))).json()[
        "files"
    ]

    assert refused == {
        "file_name": FILE_NAME,
        "outcome": "refused",
        "detail": "No se ha podido leer la línea 2 del fichero.",
        "steps": refused["steps"],
    }
    assert api.get("/api/statements").json()["statements"] == []


def test_a_file_with_no_one_account_of_its_bank_is_refused(
    tmp_path: Path, store_path: Path
) -> None:
    two_accounts = tmp_path / "two.sql"
    two_accounts.write_text(
        DEMO_STARTUP_DATA.read_text("utf-8")
        + "INSERT INTO account (name, kind, bank, start_date) "
        "VALUES ('Openbank ahorro', 'bank', 'openbank', '2026-11-01');",
        "utf-8",
    )
    app = create_app(
        store_path, capture_token="t", startup_data=two_accounts, now=lambda: NOW
    )
    with TestClient(app) as api:
        (refused,) = upload(api, (FILE_NAME, NOVEMBER)).json()["files"]

    assert refused["outcome"] == "refused"
    assert refused["detail"] == (
        "No hay una sola cuenta del banco de este extracto a la que subirlo."
    )


def test_no_long_number_of_the_file_is_stored_or_answered(
    api: TestClient, store_path: Path
) -> None:
    answers = [
        upload(api, (f"extracto {OPENBANK_ACCOUNT_NUMBER}.xls", NOVEMBER)),
        api.get("/api/statements"),
        api.get("/api/changes"),
    ]

    assert [a.status_code for a in answers] == [200, 200, 200]
    for number in (
        OPENBANK_ACCOUNT_NUMBER,
        OPENBANK_ACCOUNT_NUMBER[-10:],
        OPENBANK_CARD_NUMBER,
        OPENBANK_CARD_NUMBER[-8:],
        "98765432",  # the mandate reference
    ):
        assert_nowhere(number, answers, store_path)


def counts(imported: dict[str, object]) -> tuple[object, ...]:
    """Lines read, already uploaded and joined, and movements created."""
    return (
        *(imported[f"lines_{n}"] for n in ("read", "already_uploaded", "joined")),
        len(imported["movements_created"]),  # type: ignore[arg-type]
    )


def test_an_upload_that_leaves_a_stretch_missing_says_between_which_days(
    api: TestClient,
) -> None:
    upload(api, (FILE_NAME, NOVEMBER))
    # Its balance before the line is not the last one (1.175,30): lines are missing.
    later = (
        "20/11/2026",
        "20/11/2026",
        "CARGO POR SERVICIO EJEMPLO",
        "-10,13",
        "701,17",
    )

    (imported,) = upload(api, ("later.xls", openbank_account_file(later))).json()[
        "files"
    ]

    assert imported["warning"] == (
        "Falta un tramo del extracto entre el 04/11/2026 y el 20/11/2026: sube el "
        "fichero que lo cubre."
    )


def test_an_upload_that_follows_the_last_one_warns_nothing(api: TestClient) -> None:
    upload(api, (FILE_NAME, NOVEMBER))
    later = (
        "20/11/2026",
        "20/11/2026",
        "CARGO POR SERVICIO EJEMPLO",
        "-10,13",
        "1.165,17",
    )

    (imported,) = upload(api, ("later.xls", openbank_account_file(later))).json()[
        "files"
    ]

    assert imported["warning"] is None


def test_a_stretch_missing_before_the_last_upload_is_not_warned_again(
    api: TestClient,
) -> None:
    upload(api, (FILE_NAME, NOVEMBER))
    gap = ("20/11/2026", "20/11/2026", "CARGO POR SERVICIO EJEMPLO", "-10,13", "701,17")
    upload(api, ("later.xls", openbank_account_file(gap)))
    chained = (
        "23/11/2026",
        "23/11/2026",
        "CARGO POR SERVICIO EJEMPLO",
        "-3,09",
        "698,08",
    )

    (imported,) = upload(api, ("last.xls", openbank_account_file(chained))).json()[
        "files"
    ]

    assert imported["warning"] is None


def test_a_file_that_chains_with_one_uploaded_the_same_day_warns_nothing(
    api: TestClient,
) -> None:
    upload(api, (FILE_NAME, NOVEMBER))
    gap = ("20/11/2026", "20/11/2026", "CARGO POR SERVICIO EJEMPLO", "-10,13", "701,17")
    upload(api, ("later.xls", openbank_account_file(gap)))
    chained = (
        "20/11/2026",
        "20/11/2026",
        "CARGO POR SERVICIO EJEMPLO",
        "-3,09",
        "698,08",
    )

    (imported,) = upload(api, ("same-day.xls", openbank_account_file(chained))).json()[
        "files"
    ]

    assert imported["warning"] is None
