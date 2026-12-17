from fastapi.testclient import TestClient


def test_the_accounts_come_with_their_balances_and_the_cards_they_pay_from(
    api: TestClient,
) -> None:
    accounts = api.get("/api/accounts").json()["accounts"]

    assert [(a["name"], a["kind"], a["bank"]) for a in accounts] == [
        ("Openbank", "bank", "openbank"),
        ("CaixaBank", "bank", "caixabank"),
        ("Efectivo", "cash", None),
        ("Inversiones", "investments", None),
    ]
    openbank = accounts[0]
    assert (
        openbank["start_date"],
        openbank["opening_balance_cents"],
        openbank["balance_cents"],
    ) == ("2026-11-01", 150000, 150000)
    # Each card with its kind, name, whether its digits are set, never which, and the
    # figure it starts from.
    assert openbank["cards"][1:] == [
        {
            "id": openbank["cards"][1]["id"],
            "kind": "credit",
            "name": "Tarjeta de crédito",
            "last4_set": True,
            "start_date": "2026-11-01",
            "opening_cents": 12000,
        },
        {
            "id": openbank["cards"][2]["id"],
            "kind": "virtual",
            "name": "Tarjeta virtual",
            "last4_set": True,
            "start_date": "2026-11-01",
            "opening_cents": 3000,
        },
    ]
    assert [a["cards"] for a in accounts[2:]] == [[], []]


def test_a_balance_is_the_opening_balance_plus_the_movements_since_the_start_date(
    api: TestClient,
) -> None:
    for day, cents in (
        ("2026-10-30", -999),
        ("2026-11-04", -1240),
        ("2026-11-04", 500),
    ):
        api.post(
            "/api/movements",
            json={"account": "Efectivo", "amount_cents": cents, "date": day},
        )

    cash = api.get("/api/accounts").json()["accounts"][2]

    assert cash["balance_cents"] == 5000 - 1240 + 500
