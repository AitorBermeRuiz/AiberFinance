"""An advance notice of a direct debit sets the expected payment it matches: its amount and
day, announced by the bank. It is still an expected payment: no movement is created."""

from collections.abc import Callable
from typing import Any

import httpx2
from conftest import CAPTURE_TOKEN, CARD_PURCHASE
from fastapi.testclient import TestClient

# The tests' day is 5 November 2026.
DEBIT = (
    "Te informamos de que recibirás un cargo por importe de 322,09 EUR de RENTING "
    "EJEMPLO S.A. en tu cuenta acabada en  ***0000 el día 2026-11-16. +info: 900 000 "
    "000 o 910 000 000"
)


def announce(api: TestClient, raw_text: str = DEBIT) -> None:
    answer = api.post(
        "/api/capture/notices",
        json={
            "source": "openbank",
            "raw_text": raw_text,
            "received_at": "2026-11-04T09:15:30+01:00",
        },
        headers={"X-Api-Token": CAPTURE_TOKEN},
    )
    assert answer.json()["status"] == "advance_notice", answer.text


def add_renting(api: TestClient, match_text: str = "Renting Ejemplo") -> None:
    answer = api.post(
        "/api/recurring",
        json={
            "match_text": match_text,
            "amount_cents": 31826,
            "frequency": "monthly",
            "day": 14,
            "category": "Otros",
            "account": "Openbank",
        },
    )
    assert answer.status_code == 200, answer.text


def month(api: TestClient, month: str = "2026-11") -> dict[str, Any]:
    body: dict[str, Any] = api.get("/api/recurring", params={"month": month}).json()
    return body


def test_an_advance_notice_sets_the_amount_and_day_of_the_payment_it_matches(
    api: TestClient,
) -> None:
    add_renting(api)
    announce(api)

    (payment,) = month(api)["payments"]
    assert (
        payment["status"],
        payment["announced"],
        payment["day"],
        payment["amount_cents"],
    ) == ("expected", True, 16, 32209)
    assert month(api)["totals"]["personal_cents"] == 32209
    assert api.get("/api/inbox").json()["count"] == 0


def test_an_advance_notice_creates_no_movement(api: TestClient) -> None:
    add_renting(api)
    before = api.get("/api/inbox").json()["movements"]

    announce(api)

    assert api.get("/api/inbox").json()["movements"] == before == []
    assert api.get("/api/summary").status_code == 200


def test_an_advance_notice_only_sets_the_month_it_is_due_in(api: TestClient) -> None:
    add_renting(api)
    announce(api)

    (december,) = month(api, "2026-12")["payments"]
    assert (december["announced"], december["day"], december["amount_cents"]) == (
        False,
        14,
        31826,
    )


def test_a_payment_with_no_notice_is_not_announced(api: TestClient) -> None:
    add_renting(api)

    (payment,) = month(api)["payments"]
    assert (payment["announced"], payment["day"]) == (False, 14)


def test_the_charge_that_arrives_fulfils_the_announced_payment(
    api: TestClient, capture: Callable[..., httpx2.Response]
) -> None:
    add_renting(api, "SUSCRIPCION EJEMPLO")
    announce(api, DEBIT.replace("RENTING EJEMPLO S.A.", "SUSCRIPCION EJEMPLO ES"))

    capture(CARD_PURCHASE.replace("SUPERMERCADO EJEMPLO ES", "SUSCRIPCION EJEMPLO ES"))

    (payment,) = month(api)["payments"]
    assert (payment["status"], payment["announced"]) == ("arrived", False)


def test_the_charge_of_the_announced_date_fulfils_the_announced_month(
    api: TestClient, capture: Callable[..., httpx2.Response]
) -> None:
    # Due on the 1st, announced for the 30th: the 30th is nearer the next month's 1st.
    add_renting(api, "SUSCRIPCION EJEMPLO")
    api.patch("/api/recurring/1", json={"day": 1})
    announce(
        api,
        DEBIT.replace("RENTING EJEMPLO S.A.", "SUSCRIPCION EJEMPLO ES").replace(
            "2026-11-16", "2026-11-30"
        ),
    )

    capture(
        CARD_PURCHASE.replace(
            "SUPERMERCADO EJEMPLO ES", "SUSCRIPCION EJEMPLO ES"
        ).replace("03/11", "30/11")
    )

    (november,) = month(api)["payments"]
    (december,) = month(api, "2026-12")["payments"]
    assert (november["status"], november["announced"], november["day"]) == (
        "arrived",
        False,
        30,
    )
    assert (december["status"], december["announced"]) == ("expected", False)
