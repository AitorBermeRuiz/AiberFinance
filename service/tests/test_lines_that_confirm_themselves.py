"""Three kinds of statement line skip the Inbox, by built-in rules: a sent Bizum whose memo names exactly one category, a cash
machine withdrawal or deposit, and two lines of one merchant and day that cancel out.
Deleting a built-in rule's row turns it off."""

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from conftest import openbank_account_file, upload
from fastapi.testclient import TestClient


def lines(api: TestClient, *rows: tuple[str, str]) -> list[int]:
    """Upload lines of 05/11/2026 as (text, amount), newest last as written below; the
    movements created from them."""
    written = [
        ("05/11/2026", "05/11/2026", text, amount, "900,00") for text, amount in rows
    ]
    (file,) = upload(api, ("e.xls", openbank_account_file(*reversed(written)))).json()[
        "files"
    ]
    assert file["outcome"] == "imported", file
    created: list[int] = file["movements_created"]
    return created


def movement(api: TestClient, movement_id: int) -> dict[str, Any]:
    answer: dict[str, Any] = api.get(f"/api/movements/{movement_id}").json()
    return answer


def bizum(memo: str) -> tuple[str, str]:
    return (f"BIZUM A FAVOR DE FELIPE R V CONCEPTO: {memo}", "-11,30")


def remove_the_rule(store_path: Path, code: str) -> None:
    with closing(sqlite3.connect(store_path)) as connection, connection:
        connection.execute("DELETE FROM rule WHERE built_in_code = ?", (code,))


def test_a_sent_bizum_whose_memo_names_one_category_is_confirmed_in_it(
    api: TestClient,
) -> None:
    (created,) = lines(api, bizum("Ocio tarta"))

    sent = movement(api, created)

    assert sent["status"] == "confirmed"
    assert [s["category"] for s in sent["splits"]] == ["Ocio"]
    assert sent["proposal"]["basis"] == "built_in"
    assert "Ocio" in sent["proposal"]["reason"]
    assert api.get("/api/inbox").json()["count"] == 0


def test_a_memo_that_names_two_categories_or_abbreviates_one_follows_the_usual_proposal(
    api: TestClient,
) -> None:
    created = lines(api, bizum("Ocio y Ropa tarta"), bizum("Oc. tarta"))

    for movement_id in created:
        assert movement(api, movement_id)["status"] == "pending"
        assert movement(api, movement_id)["proposal"]["basis"] != "built_in"


def test_the_categories_are_read_without_case_or_accents_and_in_whole_words(
    api: TestClient,
) -> None:
    created = lines(api, bizum("alimentacion del finde"), bizum("Ocios tarta"))

    assert [movement(api, m)["status"] for m in created] == ["confirmed", "pending"]


def test_an_atm_withdrawal_is_a_confirmed_transfer_to_efectivo(api: TestClient) -> None:
    (created,) = lines(
        api,
        (
            "DISPOSICION EN CAJERO CON LA TARJETA : 4000123456780000 EL 2026-11-03",
            "-85,00",
        ),
    )

    withdrawal = movement(api, created)
    cash = movement(api, withdrawal["transfer"]["pair_id"])

    assert (withdrawal["status"], withdrawal["splits"]) == ("confirmed", [])
    assert withdrawal["transfer"]["other_account"] == "Efectivo"
    assert (cash["account"], cash["amount_cents"], cash["status"]) == (
        "Efectivo",
        8500,
        "confirmed",
    )
    assert withdrawal["proposal"]["basis"] == "built_in"
    assert api.get("/api/inbox").json()["count"] == 0


def test_a_cash_deposit_goes_the_other_way(api: TestClient) -> None:
    (created,) = lines(
        api, ("INGRESO EN CAJERO CON LA TARJETA : 4000123456780000", "115,00")
    )

    deposit = movement(api, created)
    cash = movement(api, deposit["transfer"]["pair_id"])

    assert (cash["account"], cash["amount_cents"]) == ("Efectivo", -11500)
    assert deposit["status"] == cash["status"] == "confirmed"


def test_two_lines_of_one_merchant_and_day_that_cancel_out_are_an_expense_and_its_refund(
    api: TestClient,
) -> None:
    # The refund first in the file: the expense is still recorded before it.
    created = lines(api, ("TIENDA EJEMPLO", "26,40"), ("TIENDA EJEMPLO", "-26,40"))
    by_amount = {movement(api, m)["amount_cents"]: m for m in created}
    expense, refund = by_amount[-2640], by_amount[2640]

    paid, back = movement(api, expense), movement(api, refund)

    assert paid["status"] == back["status"] == "confirmed"
    assert paid["amount_cents"] == -2640 and back["amount_cents"] == 2640
    assert back["splits"][0]["refund_of"] == expense
    assert back["proposal"]["basis"] == "built_in"
    assert api.get("/api/inbox").json()["count"] == 0


def test_with_the_rows_of_the_built_in_rules_removed_the_lines_are_proposed_as_usual(
    api: TestClient, store_path: Path
) -> None:
    remove_the_rule(store_path, "category_in_memo")
    remove_the_rule(store_path, "atm")

    created = lines(
        api,
        bizum("Ocio tarta"),
        (
            "DISPOSICION EN CAJERO CON LA TARJETA : 4000123456780000 EL 2026-11-03",
            "-85,00",
        ),
    )

    assert [movement(api, m)["status"] for m in created] == ["pending", "pending"]
    assert all(movement(api, m)["proposal"]["basis"] != "built_in" for m in created)
