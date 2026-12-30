"""A memo finds its expense when it is misspelled, and when the expense comes later."""

from typing import Any

import pytest
from conftest import (
    Capture,
    FakeAI,
    card_purchase_line,
    openbank_account_file,
    upload,
)
from fastapi.testclient import TestClient
from test_entering_a_movement_by_hand import enter
from test_managing_expense_rules import add_rule
from test_proposing_an_incoming_payment import purchase
from test_proposing_an_incoming_payment_by_a_rule import (
    bizum,
    income,
    movement,
    refund,
)

UNKNOWN = "unknown_expense"


def early(api: TestClient, day: str, memo: str, cents: int = 350) -> int:
    """A made-up payment received on day ('2026-11-01'), entered by hand; its id."""
    movement_id: int = enter(api, amount_cents=cents, date=day, memo=memo).json()["id"]
    return movement_id


def basis(api: TestClient, payment: int) -> str:
    found: str = movement(api, payment)["proposal"]["basis"]
    return found


@pytest.mark.parametrize(
    "memo",
    [
        "Musiva",  # another letter
        "Mussica",  # one too many
        "Musca",  # one missing
        "Muisca",  # two swapped
        "pago músicq noviembre",
    ],
)
def test_a_memo_with_one_letter_wrong_finds_its_merchant(
    api: TestClient, capture: Capture, memo: str
) -> None:
    charge = purchase(capture, "01/11", "21,00", "MUSICA EJEMPLO ES")
    purchase(capture, "04/11", "33,79", "CINES EJEMPLO ES")  # the latest it fits

    payment = bizum(capture, "3,50", memo=memo)

    assert movement(api, payment)["splits"] == [refund(350, charge)]
    assert basis(api, payment) == "memo_merchant"


@pytest.mark.parametrize(
    ("memo", "merchant"),
    [
        ("copas", "ROPAS EJEMPLO ES"),  # one letter apart, but short
        ("Musuva", "MUSICA EJEMPLO ES"),  # two letters wrong
        ("camisa", "CAMISERIA EJEMPLO ES"),  # only the start resembles it
    ],
)
def test_a_word_that_only_resembles_a_merchant_does_not_name_it(
    api: TestClient, capture: Capture, memo: str, merchant: str
) -> None:
    purchase(capture, "01/11", "21,00", merchant)

    assert basis(api, bizum(capture, "3,50", memo=memo)) == UNKNOWN


def test_a_merchant_named_letter_by_letter_wins_over_one_that_resembles_it(
    api: TestClient, capture: Capture
) -> None:
    tailor = purchase(capture, "01/11", "21,00", "MODISTA EJEMPLO ES")
    purchase(capture, "04/11", "21,00", "MODISTO EJEMPLO ES")
    assert movement(api, bizum(capture, "15,00", memo="modista"))["splits"] == [
        refund(1500, tailor)
    ]

    # With no room there, the word is still well spelled: it names no other shop.
    assert basis(api, bizum(capture, "8,00", memo="modista")) == UNKNOWN


def test_a_misspelled_display_name_finds_its_merchant(
    api: TestClient, capture: Capture
) -> None:
    add_rule(api, "GRUPO HOSTELERO", "Ocio", display_name="Asador Ejemplo")
    dinner = purchase(capture, "01/11", "52,61", "GRUPO HOSTELERO EJEMPLO ES")

    payment = bizum(capture, "18,35", memo="cena asadro")

    assert movement(api, payment)["splits"] == [refund(1835, dinner)]


def test_an_earlier_expense_with_room_wins_over_a_later_one(
    api: TestClient, capture: Capture
) -> None:
    october = purchase(capture, "20/10", "5,00", "MUSICA EJEMPLO ES")
    november = purchase(capture, "03/11", "21,00", "MUSICA EJEMPLO ES")

    first, second = (early(api, "2026-11-01", "musica") for _ in range(2))

    assert movement(api, first)["splits"] == [refund(350, october)]
    assert movement(api, second)["splits"] == [refund(350, november)]


@pytest.mark.parametrize("charge_first", [True, False])
def test_a_memo_reaches_an_expense_up_to_5_days_later(
    api: TestClient, capture: Capture, charge_first: bool
) -> None:
    if charge_first:
        purchase(capture, "03/11", "21,00", "MUSICA EJEMPLO ES")
    too_early = early(api, "2026-10-28", "musica")
    in_time = early(api, "2026-10-29", "musica")
    if not charge_first:
        purchase(capture, "03/11", "21,00", "MUSICA EJEMPLO ES")

    assert movement(api, too_early)["splits"] == [income(350, "Otros ingresos")]
    assert basis(api, in_time) == "memo_merchant"


def test_a_payment_too_many_does_not_go_to_the_next_months_charge(
    api: TestClient, capture: Capture
) -> None:
    october = purchase(capture, "06/10", "3,50", "MUSICA EJEMPLO ES")
    paid, again = (early(api, "2026-10-08", "musica") for _ in range(2))

    november = purchase(capture, "05/11", "3,50", "MUSICA EJEMPLO ES")

    assert movement(api, paid)["splits"] == [refund(350, october)]
    assert movement(api, again)["splits"] == [income(350, "Otros ingresos")]
    assert movement(api, november)["remaining_cents"] == 350


def bizum_line(day: str, who: str, memo: str, amount: str) -> tuple[str, ...]:
    return (day, day, f"BIZUM DE {who} CONCEPTO {memo}", amount, "900,00")


def payments(api: TestClient) -> list[dict[str, Any]]:
    """The payments that wait in the Inbox, the oldest first."""
    found = [
        m
        for m in api.get("/api/inbox").json()["movements"]
        if m["amount_cents"] > 0 and m["transfer"] is None
    ]
    return sorted(found, key=lambda m: (m["date"], m["id"]))


def expense(api: TestClient, merchant: str) -> dict[str, Any]:
    [found] = [
        m for m in api.get("/api/movements").json() if merchant in (m["merchant"] or "")
    ]
    assert isinstance(found, dict)
    return found


def test_a_payment_two_days_before_its_expense_in_one_upload_is_its_refund(
    api: TestClient,
) -> None:
    file = openbank_account_file(
        card_purchase_line("03/11/2026", "MUSICA EJEMPLO", "-21,00", "879,00"),
        bizum_line("01/11/2026", "ANA L G", "Musiva", "3,50"),
        card_purchase_line("28/10/2026", "CINES EJEMPLO", "-41,13", "896,50"),
    )

    assert upload(api, ("cuenta.xls", file)).status_code == 200

    [payment] = payments(api)
    charge = expense(api, "MUSICA")
    assert payment["splits"] == [refund(350, charge["id"])]
    assert payment["proposal"]["basis"] == "memo_merchant"
    assert payment["status"] == "pending"


@pytest.mark.parametrize("arrives", ["upload", "notice"])
def test_an_expense_that_arrives_later_takes_the_payment_from_another_expense(
    api: TestClient, capture: Capture, ai: FakeAI, arrives: str
) -> None:
    other = purchase(capture, "31/10", "41,13", "CINES EJEMPLO ES")
    ai.refund = [(other, 350)]  # nothing in the memo says so: the AI's guess
    payment = early(api, "2026-11-01", "Muisca")
    before = movement(api, payment)
    assert before["splits"] == [refund(350, other)]

    if arrives == "notice":
        purchase(capture, "03/11", "21,00", "MUSICA EJEMPLO ES")
    else:
        line = card_purchase_line("03/11/2026", "MUSICA EJEMPLO", "-21,00", "879,00")
        file = openbank_account_file(line)
        assert upload(api, ("cuenta.xls", file)).status_code == 200

    charge = expense(api, "MUSICA")
    assert movement(api, payment)["splits"] == [refund(350, charge["id"])]
    assert basis(api, payment) == "memo_merchant"
    assert movement(api, other)["remaining_cents"] == 4113

    change = api.get("/api/changes").json()["changes"][0]
    assert api.post(f"/api/changes/{change['id']}/undo").status_code == 200
    assert movement(api, payment) == before


def test_an_expense_searches_again_only_the_earlier_payments_whose_memo_names_it(
    api: TestClient, capture: Capture, ai: FakeAI
) -> None:
    named = early(api, "2026-11-01", "musica")
    early(api, "2026-11-01", "cena", 400)
    enter(api, amount_cents=500, date="2026-11-01")  # no memo
    confirmed = early(api, "2026-11-01", "musica", 600)
    assert api.post(f"/api/movements/{confirmed}/confirm").status_code == 200
    ai.refund_questions.clear()

    charge = purchase(capture, "03/11", "21,00", "MUSICA EJEMPLO ES")

    assert [q.amount_cents for q in ai.refund_questions] == [350]
    assert movement(api, named)["splits"] == [refund(350, charge)]
    assert movement(api, confirmed)["splits"] == [income(600, "Otros ingresos")]


@pytest.mark.parametrize("charge_first", [True, False])
def test_six_payments_of_a_subscription_share_its_charge_and_never_exceed_it(
    api: TestClient, charge_first: bool
) -> None:
    memos = ["Musica", "musiva", "Mussica", "Muisca nov", "MÚSICA", "la musicq"]
    charge = card_purchase_line("03/11/2026", "MUSICA EJEMPLO", "-21,00", "879,00")
    # Some before the charge and some after; a seventh finds no room left.
    paid = [
        bizum_line(f"0{day}/11/2026", f"PERSONA {'ABCDEFG'[n]}", memo, "3,50")
        for n, (day, memo) in enumerate(
            zip([1, 1, 2, 3, 4, 4, 5], [*memos, "musica"], strict=True)
        )
    ]
    files = [[charge], paid] if charge_first else [paid, [charge]]

    for n, lines in enumerate(files):
        file = openbank_account_file(*reversed(lines))
        assert upload(api, (f"cuenta{n}.xls", file)).status_code == 200

    music = expense(api, "MUSICA")
    assert (music["refunded_cents"], music["remaining_cents"]) == (2100, 0)
    *six, seventh = payments(api)
    assert [p["splits"] for p in six] == [[refund(350, music["id"])]] * 6
    assert seventh["splits"] == [income(350, "Otros ingresos")]
