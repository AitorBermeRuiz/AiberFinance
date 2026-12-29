from collections.abc import Callable
from typing import Any

import httpx2
from fastapi.testclient import TestClient
from test_proposing_an_incoming_payment import expect_back, purchase

Capture = Callable[..., httpx2.Response]


def bizum(capture: Capture, amount: str, memo: str = "Cena y copas") -> int:
    """A made-up received Bizum of amount ('75,00'); '-' is no memo. Its id."""
    notice = f"Has recibido un Bizum de {amount}  EUR de Ana López G. por {memo}"
    movement_id: int = capture(notice).json()["movement_id"]
    return movement_id


def proposed_split(api: TestClient, payment: int, **query: Any) -> dict[str, Any]:
    answer = api.get(f"/api/movements/{payment}/refund-candidates", params=query)
    assert answer.status_code == 200, answer.text
    split: dict[str, Any] = answer.json()
    return split


def refund(expense: int, cents: int) -> dict[str, Any]:
    return {"amount_cents": cents, "refund_of": expense, "category": None}


def income(cents: int) -> dict[str, Any]:
    return {"amount_cents": cents, "refund_of": None, "category": "Otros ingresos"}


def test_a_payment_is_split_in_proportion_to_what_each_ticked_expense_has_left(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "01/11", "90,00", "RESTAURANTE EJEMPLO ES")
    drinks = purchase(capture, "02/11", "35,00", "BAR EJEMPLO ES")
    payment = bizum(capture, "75,00")

    split = proposed_split(api, payment, ticked=[dinner, drinks])

    assert split == {
        "amount_cents": 7500,
        "candidates": [
            {
                "id": drinks,
                "date": "2026-11-02",
                "time": "13:45",
                "merchant": "BAR EJEMPLO ES",
                "remaining_cents": 3500,
                "owed_cents": None,
                "ticked": True,
            },
            {
                "id": dinner,
                "date": "2026-11-01",
                "time": "13:45",
                "merchant": "RESTAURANTE EJEMPLO ES",
                "remaining_cents": 9000,
                "owed_cents": None,
                "ticked": True,
            },
        ],
        # 75 × 35/125 and 75 × 90/125
        "parts": [refund(drinks, 2100), refund(dinner, 5400)],
        "split_cents": 7500,
    }


def test_the_missing_cents_go_to_the_parts_with_the_largest_fractions(
    api: TestClient, capture: Capture
) -> None:
    museum = purchase(capture, "30/10", "35,00", "MUSEO EJEMPLO ES")
    cinema = purchase(capture, "31/10", "35,00", "CINES EJEMPLO ES")
    bar = purchase(capture, "01/11", "25,00", "BAR EJEMPLO ES")
    cafe = purchase(capture, "02/11", "35,00", "CAFETERIA EJEMPLO ES")
    dinner = purchase(capture, "03/11", "90,00", "RESTAURANTE EJEMPLO ES")
    payment = bizum(capture, "10,00")

    split = proposed_split(api, payment, ticked=[bar, cafe, dinner])
    tied = proposed_split(api, payment, ticked=[museum, cinema, cafe])

    # In cents: 1000 × 90/150 is 600, 1000 × 35/150 is 233 and a third, 1000 × 25/150
    # is 166 and two thirds. Rounded down they are a cent short, and it goes to the
    # largest fraction: the two thirds.
    assert split["parts"] == [refund(dinner, 600), refund(cafe, 233), refund(bar, 167)]
    assert split["split_cents"] == 1000
    # A third of a cent each: the tie goes to the first candidate, the latest.
    assert tied["parts"] == [
        refund(cafe, 334),
        refund(cinema, 333),
        refund(museum, 333),
    ]


def test_what_ticked_expenses_are_owed_is_paid_first_the_oldest_first(
    api: TestClient, capture: Capture
) -> None:
    museum = purchase(capture, "20/10", "25,00", "MUSEO EJEMPLO ES")
    cinema = purchase(capture, "31/10", "70,00", "CINES EJEMPLO ES")
    dinner = purchase(capture, "01/11", "90,00", "RESTAURANTE EJEMPLO ES")
    expect_back(api, museum, 2500)
    expect_back(api, cinema, 5500)
    payment = bizum(capture, "75,00")

    split = proposed_split(api, payment, ticked=[museum, cinema, dinner])
    alone = proposed_split(api, payment, ticked=[museum])

    # 25 € the museum is owed, then 50 € of the 55 € owed by the cinema: nothing is
    # left for the dinner.
    assert split["parts"] == [refund(cinema, 5000), refund(museum, 2500)]
    assert [c["owed_cents"] for c in split["candidates"]] == [None, 5500, 2500]
    # With no other expense ticked, what the museum is not owed is income.
    assert alone["parts"] == [refund(museum, 2500), income(5000)]


def test_a_typed_amount_is_kept_and_the_rest_is_split_again(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "01/11", "90,00", "RESTAURANTE EJEMPLO ES")
    drinks = purchase(capture, "02/11", "35,00", "BAR EJEMPLO ES")
    cafe = purchase(capture, "03/11", "35,00", "CAFETERIA EJEMPLO ES")
    payment = bizum(capture, "75,00")
    ticked = [dinner, drinks, cafe]

    split = proposed_split(api, payment, ticked=ticked, typed=[f"{drinks}:2500"])
    over = proposed_split(api, payment, ticked=ticked, typed=[f"{dinner}:8000"])

    # 25 € typed; the other 50 € in proportion: 50 × 35/125 and 50 × 90/125.
    assert split["parts"] == [
        refund(cafe, 1400),
        refund(drinks, 2500),
        refund(dinner, 3600),
    ]
    assert split["split_cents"] == 7500
    # Typed over the payment: nothing is left for the others.
    assert over["parts"] == [refund(dinner, 8000)]
    assert over["split_cents"] == 8000


def test_what_does_not_fit_in_the_ticked_expenses_is_income(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "01/11", "90,00", "RESTAURANTE EJEMPLO ES")
    drinks = purchase(capture, "02/11", "35,00", "BAR EJEMPLO ES")
    payment = bizum(capture, "75,00")

    too_little = proposed_split(api, payment, ticked=[drinks])
    typed_over = proposed_split(
        api, payment, ticked=[dinner, drinks], typed=[f"{drinks}:4500"]
    )

    assert too_little["parts"] == [refund(drinks, 3500), income(4000)]
    # 45 € typed where 35 € are left: 10 € are income, and 75 − 45 go to the dinner.
    assert typed_over["parts"] == [
        refund(drinks, 3500),
        refund(dinner, 3000),
        income(1000),
    ]
    assert typed_over["split_cents"] == 7500


def test_a_search_reaches_expenses_older_than_30_days(
    api: TestClient, capture: Capture
) -> None:
    shop = purchase(capture, "15/09", "70,00", "TIENDA EJEMPLO ES")
    bar = purchase(capture, "02/11", "35,00", "BAR EJEMPLO ES")
    gift = api.post(
        "/api/movements",
        json={
            "account": "Efectivo",
            "amount_cents": -4500,
            "date": "2026-08-01",
            "memo": "Tienda de regalos",
        },
    ).json()["id"]
    payment = bizum(capture, "25,00")

    listed = proposed_split(api, payment)
    found = proposed_split(api, payment, q="tienda")
    ticked = proposed_split(api, payment, ticked=[shop])

    assert [c["id"] for c in listed["candidates"]] == [bar]
    assert [(c["id"], c["merchant"], c["time"]) for c in found["candidates"]] == [
        (shop, "TIENDA EJEMPLO ES", "13:45"),
        (gift, "Tienda de regalos", None),
    ]
    assert [(c["id"], c["ticked"]) for c in ticked["candidates"]] == [
        (bar, False),
        (shop, True),
    ]
    assert ticked["parts"] == [refund(shop, 2500)]


def test_a_payment_does_not_count_its_own_parts_against_what_is_left(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "02/11", "90,00", "RESTAURANTE EJEMPLO ES")
    first = bizum(capture, "25,00", memo="-")
    second = bizum(
        capture, "25,00", memo="-"
    )  # also proposed as a refund of the dinner

    split = proposed_split(api, first, ticked=[dinner])

    # 90 € less the second payment's 25 €: the first one's are what it would replace.
    assert split["candidates"][0]["remaining_cents"] == 6500
    assert split["parts"] == [refund(dinner, 2500)]
    assert api.get(f"/api/movements/{second}").json()["splits"][0]["refund_of"] == (
        dinner
    )


def test_saving_parts_confirms_the_payment_and_lowers_what_each_expense_has_left(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "01/11", "90,00", "RESTAURANTE EJEMPLO ES")
    drinks = purchase(capture, "02/11", "35,00", "BAR EJEMPLO ES")
    payment = bizum(capture, "75,00")

    answer = api.put(
        f"/api/movements/{payment}/splits",
        json={
            "parts": [
                {"refund_of": dinner, "amount_cents": 5000},
                {"refund_of": drinks, "amount_cents": 2000},
                {"category": "Otros ingresos", "amount_cents": 500},
            ],
            "note": "Cena y copas",
        },
    )

    assert answer.status_code == 200, answer.text
    assert answer.json()["summary"] == (
        "Confirmado Ana López G. 75,00 € del 05/11 en Reembolso, Reembolso, "
        "Otros ingresos."
    )
    movement = api.get(f"/api/movements/{payment}").json()
    assert (movement["status"], movement["note"]) == ("confirmed", "Cena y copas")
    assert movement["splits"] == [
        {"amount_cents": 5000, "kind": "refund", "category": None, "refund_of": dinner},
        {"amount_cents": 2000, "kind": "refund", "category": None, "refund_of": drinks},
        {
            "amount_cents": 500,
            "kind": "income",
            "category": "Otros ingresos",
            "refund_of": None,
        },
    ]
    assert api.get(f"/api/movements/{dinner}").json()["remaining_cents"] == 4000
    assert api.get(f"/api/movements/{drinks}").json()["remaining_cents"] == 1500


def save_parts(api: TestClient, payment: int, parts: list[Any]) -> httpx2.Response:
    return api.put(f"/api/movements/{payment}/splits", json={"parts": parts})


def test_parts_that_do_not_sum_the_payment_are_refused(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "01/11", "90,00", "RESTAURANTE EJEMPLO ES")
    drinks = purchase(capture, "02/11", "35,00", "BAR EJEMPLO ES")
    payment = bizum(capture, "75,00")
    before = api.get(f"/api/movements/{payment}").json()

    answer = save_parts(
        api,
        payment,
        [
            {"refund_of": dinner, "amount_cents": 5000},
            {"refund_of": drinks, "amount_cents": 2000},
        ],
    )

    assert answer.status_code == 422
    assert answer.json() == {
        "detail": "Las partes suman 70,00 € y la entrada es de 75,00 €."
    }
    assert api.get(f"/api/movements/{payment}").json() == before


def test_a_refund_part_over_what_its_expense_has_left_is_refused_saying_why(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "01/11", "90,00", "RESTAURANTE EJEMPLO ES")
    drinks = purchase(capture, "02/11", "35,00", "BAR EJEMPLO ES")
    payment = bizum(capture, "75,00")
    before = api.get(f"/api/movements/{payment}").json()

    answer = save_parts(
        api,
        payment,
        [
            {"refund_of": dinner, "amount_cents": 3000},
            {"refund_of": drinks, "amount_cents": 4500},
        ],
    )

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "A BAR EJEMPLO ES le quedan 35,00 € por devolver: no cabe un "
        "reembolso de 45,00 €."
    }
    assert api.get(f"/api/movements/{payment}").json() == before
    assert api.get(f"/api/movements/{drinks}").json()["remaining_cents"] == 3500


def test_parts_name_an_income_category_or_each_expense_once(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "01/11", "90,00", "RESTAURANTE EJEMPLO ES")
    payment = bizum(capture, "75,00")
    before = api.get(f"/api/movements/{payment}").json()

    answers = [
        save_parts(
            api,
            payment,
            [
                {"refund_of": dinner, "amount_cents": 5000},
                {"refund_of": dinner, "amount_cents": 2500},
            ],
        ),
        save_parts(
            api,
            payment,
            [
                {"refund_of": dinner, "amount_cents": 5000},
                {"category": "Ocio", "amount_cents": 2500},
            ],
        ),
        save_parts(
            api,
            payment,
            [{"refund_of": dinner, "category": "Otros ingresos", "amount_cents": 7500}],
        ),
        api.put(
            f"/api/movements/{payment}/splits",
            json={
                "category": "Otros ingresos",
                "parts": [{"category": "Otros ingresos", "amount_cents": 7500}],
            },
        ),
    ]

    assert [a.status_code for a in answers] == [422, 422, 422, 422]
    assert [a.json()["detail"] for a in answers[:2]] == [
        "Un gasto no puede estar en dos partes.",
        "No hay ninguna categoría de ingreso «Ocio».",
    ]
    assert api.get(f"/api/movements/{payment}").json() == before


def test_only_money_in_is_split_into_parts(api: TestClient, capture: Capture) -> None:
    dinner = purchase(capture, "01/11", "90,00", "RESTAURANTE EJEMPLO ES")
    drinks = purchase(capture, "02/11", "35,00", "BAR EJEMPLO ES")
    before = api.get(f"/api/movements/{drinks}").json()

    answers = [
        save_parts(api, drinks, [{"refund_of": dinner, "amount_cents": 3500}]),
        api.get(f"/api/movements/{drinks}/refund-candidates"),
    ]

    assert [a.status_code for a in answers] == [409, 409]
    assert [a.json() for a in answers] == 2 * [
        {"detail": "Solo una entrada de dinero se divide en partes."}
    ]
    assert api.get(f"/api/movements/{drinks}").json() == before


def test_ticking_what_is_not_an_expense_is_refused(
    api: TestClient, capture: Capture
) -> None:
    other = bizum(capture, "25,00")
    payment = bizum(capture, "75,00")

    answers = [
        api.get(
            f"/api/movements/{payment}/refund-candidates", params={"ticked": ticked}
        )
        for ticked in (other, 999)
    ]

    assert [a.status_code for a in answers] == [422, 422]
    assert answers[0].json() == {"detail": "No hay ningún gasto con ese número."}


def test_two_amounts_typed_for_one_expense_are_refused(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "01/11", "90,00", "RESTAURANTE EJEMPLO ES")
    payment = bizum(capture, "75,00")

    answer = api.get(
        f"/api/movements/{payment}/refund-candidates",
        params={"typed": [f"{dinner}:2500", f"{dinner}:3500"]},
    )

    assert answer.status_code == 422
    assert answer.json() == {"detail": "Un gasto no puede tener dos importes."}


def test_undoing_saved_parts_puts_the_proposed_refund_back(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "02/11", "90,00", "RESTAURANTE EJEMPLO ES")
    drinks = purchase(capture, "03/11", "35,00", "BAR EJEMPLO ES")
    payment = bizum(capture, "75,00", memo="-")
    before = api.get(f"/api/movements/{payment}").json()
    change_id = save_parts(
        api,
        payment,
        [
            {"refund_of": dinner, "amount_cents": 5400},
            {"refund_of": drinks, "amount_cents": 2100},
        ],
    ).json()["change_id"]

    answer = api.post(f"/api/changes/{change_id}/undo")

    assert answer.status_code == 200
    assert api.get(f"/api/movements/{payment}").json() == before
    assert before["status"] == "pending"
    assert api.get(f"/api/movements/{dinner}").json()["remaining_cents"] == 1500
    assert api.get(f"/api/movements/{drinks}").json()["remaining_cents"] == 3500


def test_a_single_choice_after_parts_makes_the_whole_payment_one_split(
    api: TestClient, capture: Capture
) -> None:
    dinner = purchase(capture, "01/11", "90,00", "RESTAURANTE EJEMPLO ES")
    drinks = purchase(capture, "02/11", "35,00", "BAR EJEMPLO ES")
    payment = bizum(capture, "75,00")
    save_parts(
        api,
        payment,
        [
            {"refund_of": dinner, "amount_cents": 5400},
            {"refund_of": drinks, "amount_cents": 2100},
        ],
    )

    answer = api.put(
        f"/api/movements/{payment}/splits", json={"category": "Otros ingresos"}
    )

    assert answer.status_code == 200
    assert api.get(f"/api/movements/{payment}").json()["splits"] == [
        {
            "amount_cents": 7500,
            "kind": "income",
            "category": "Otros ingresos",
            "refund_of": None,
        }
    ]
    assert api.get(f"/api/movements/{drinks}").json()["remaining_cents"] == 3500
