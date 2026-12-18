"""A bank statement is the only thing that says a recurring payment did not arrive, and
only the owner says they stopped paying it."""

from collections.abc import Callable
from typing import Any

import httpx2
from conftest import (
    add,
    card_purchase_line,
    openbank_account_file,
    purchase,
    recurring,
    upload,
)
from fastapi.testclient import TestClient

Capture = Callable[..., httpx2.Response]


def downloaded(api: TestClient, day: str, *lines: tuple[str, ...]) -> dict[str, Any]:
    """Upload an Openbank account file downloaded on day ('DD/MM/YYYY')."""
    content = openbank_account_file(*lines, downloaded=f"{day} 9:30h")
    (file,) = upload(api, ("extracto.xls", content)).json()["files"]
    assert file["outcome"] == "imported", file
    assert isinstance(file, dict)
    return file


def only(api: TestClient, month: str) -> dict[str, Any]:
    (payment,) = recurring(api, month)["payments"]
    assert isinstance(payment, dict)
    return payment


def test_a_payment_is_missed_five_days_after_its_day_in_a_statement_without_it(
    api: TestClient,
) -> None:
    add(api, day=4)

    downloaded(api, "08/11/2026")
    assert only(api, "2026-11")["status"] == "expected"

    downloaded(api, "09/11/2026")
    assert only(api, "2026-11")["status"] == "missed"


def test_a_statement_of_another_account_never_declares_a_payment_missed(
    api: TestClient,
) -> None:
    add(api, day=4, account="CaixaBank")

    downloaded(api, "20/11/2026")

    assert only(api, "2026-11")["status"] == "expected"


def test_a_missed_payment_leaves_the_expected_figures_and_is_expected_next_month(
    api: TestClient,
) -> None:
    add(api, day=4)
    downloaded(api, "09/11/2026")

    assert recurring(api, "2026-11")["totals"] == {"personal_cents": 0, "flat_cents": 0}
    assert only(api, "2026-12")["status"] == "expected"
    assert recurring(api, "2026-12")["totals"]["personal_cents"] == 3500


def test_a_missed_payment_that_arrives_late_is_arrived(
    api: TestClient, capture: Capture
) -> None:
    add(api, day=4)
    downloaded(api, "09/11/2026")

    purchase(capture, "05/11", "GIMNASIO EJEMPLO CIUDAD ES", "35,00")

    assert only(api, "2026-11")["status"] == "arrived"


def test_the_upload_summary_lists_what_it_declared_missed_once(
    api: TestClient,
) -> None:
    add(api, day=4)

    first = downloaded(api, "09/11/2026")
    second = downloaded(api, "10/11/2026")

    assert first["recurring_missed"] == [
        {
            "month": "2026-11",
            "display_name": "Gimnasio",
            "amount_cents": 3500,
            "previous_amount_cents": None,
        }
    ]
    assert second["recurring_missed"] == []


def test_the_upload_summary_lists_a_charge_that_arrived_with_another_amount(
    api: TestClient,
) -> None:
    add(api, day=4)

    file = downloaded(
        api,
        "09/11/2026",
        card_purchase_line("04/11/2026", "GIMNASIO EJEMPLO", "-36,00", "964,00"),
    )

    assert file["recurring_missed"] == []
    assert file["recurring_changed"] == [
        {
            "month": "2026-11",
            "display_name": "Gimnasio",
            "amount_cents": 3600,
            "previous_amount_cents": 3500,
        }
    ]


def test_the_summary_reaches_the_earlier_months_a_later_download_day_crosses(
    api: TestClient,
) -> None:
    add(api, day=28)
    assert downloaded(api, "30/11/2026")["recurring_missed"] == []

    # No line of November, yet five days past the 28th now lie behind this download day.
    file = downloaded(api, "06/12/2026")

    assert [(m["month"], m["display_name"]) for m in file["recurring_missed"]] == [
        ("2026-11", "Gimnasio")
    ]
    assert only(api, "2026-11")["status"] == "missed"


def test_the_summary_reaches_earlier_months_when_the_lines_are_only_recent(
    api: TestClient,
) -> None:
    add(api, day=28)
    downloaded(api, "30/11/2026")

    file = downloaded(
        api,
        "06/12/2026",
        card_purchase_line("05/12/2026", "SUPERMERCADO EJEMPLO", "-1,10", "998,90"),
    )

    assert [m["month"] for m in file["recurring_missed"]] == ["2026-11"]


def test_a_charge_fulfilling_next_months_payment_is_listed_with_its_changed_amount(
    api: TestClient,
) -> None:
    add(api, day=1)

    file = downloaded(
        api,
        "26/11/2026",
        card_purchase_line("26/11/2026", "GIMNASIO EJEMPLO", "-36,00", "964,10"),
    )

    assert file["recurring_changed"] == [
        {
            "month": "2026-12",
            "display_name": "Gimnasio",
            "amount_cents": 3600,
            "previous_amount_cents": 3500,
        }
    ]


def test_a_late_charge_that_fulfils_the_previous_month_is_listed_for_that_month(
    api: TestClient,
) -> None:
    add(api, day=28)
    downloaded(api, "10/12/2026")  # empty: November is declared missed

    file = downloaded(
        api,
        "10/12/2026",
        card_purchase_line("04/12/2026", "GIMNASIO EJEMPLO", "-36,00", "964,00"),
    )

    assert file["recurring_changed"] == [
        {
            "month": "2026-11",
            "display_name": "Gimnasio",
            "amount_cents": 3600,
            "previous_amount_cents": 3500,
        }
    ]


def stop(api: TestClient, rule_id: int, month: str) -> Any:
    return api.post(f"/api/recurring/{rule_id}/stop", json={"month": month})


def test_stopping_a_payment_leaves_earlier_months_and_expects_nothing_from_it(
    api: TestClient, capture: Capture
) -> None:
    rule_id = add(api)["rule"]["id"]

    answer = stop(api, rule_id, "2026-12")

    assert answer.status_code == 200, answer.text
    assert answer.json()["summary"] == "Ya no pagas «Gimnasio» desde 12/2026."
    assert only(api, "2026-11")["status"] == "expected"
    assert recurring(api, "2026-12")["payments"] == []
    assert recurring(api, "2027-01")["payments"] == []
    # Its rule keeps classifying.
    movement_id = purchase(capture, "06/11", "GIMNASIO EJEMPLO CIUDAD ES", "35,00")
    movement = api.get(f"/api/movements/{movement_id}").json()
    assert movement["status"] == "confirmed"


def test_stopping_is_undone(api: TestClient) -> None:
    rule_id = add(api)["rule"]["id"]
    change_id = stop(api, rule_id, "2026-12").json()["change_id"]

    undone = api.post(f"/api/changes/{change_id}/undo")

    assert undone.status_code == 200, undone.text
    assert only(api, "2027-01")["status"] == "expected"


def test_only_a_recurring_payment_can_be_stopped(api: TestClient) -> None:
    api.post("/api/rules", json={"match_text": "SUSCRIPCION", "category": "Ocio"})
    (rule,) = api.get("/api/rules").json()["rules"]

    assert stop(api, rule["id"], "2026-12").status_code == 404
