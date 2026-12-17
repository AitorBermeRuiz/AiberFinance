from typing import Any

from fastapi.testclient import TestClient

DAYS = {"2026-10-30": -999, "2026-11-04": -1240}


def cash(api: TestClient) -> dict[str, Any]:
    accounts = api.get("/api/accounts").json()["accounts"]
    return next(a for a in accounts if a["kind"] == "cash")


def month_totals(api: TestClient) -> dict[str, Any]:
    totals: dict[str, Any] = api.get("/api/summary", params={"month": "2026-11"}).json()
    return totals


def spend(api: TestClient) -> None:
    for day, cents in DAYS.items():
        api.post(
            "/api/movements",
            json={
                "account": "Efectivo",
                "amount_cents": cents,
                "date": day,
                "category": "Ocio",
            },
        )


def test_changing_the_opening_balance_moves_the_balance_and_no_month_total(
    api: TestClient,
) -> None:
    spend(api)
    before = month_totals(api)

    answer = api.patch(
        f"/api/accounts/{cash(api)['id']}", json={"opening_balance_cents": 5037}
    )

    assert answer.status_code == 200
    assert answer.json()["summary"] == (
        "Cuenta «Efectivo»: saldo inicial de 50,00 € a 50,37 €."
    )
    assert cash(api)["balance_cents"] == 5037 - 1240
    assert month_totals(api) == before


def test_moving_the_start_date_later_takes_a_movement_out_of_the_balance_only(
    api: TestClient,
) -> None:
    spend(api)
    api.patch(f"/api/accounts/{cash(api)['id']}", json={"start_date": "2026-10-01"})
    assert cash(api)["balance_cents"] == 5000 - 999 - 1240
    before = month_totals(api)

    api.patch(f"/api/accounts/{cash(api)['id']}", json={"start_date": "2026-11-02"})

    assert cash(api)["balance_cents"] == 5000 - 1240
    assert month_totals(api) == before


def test_undoing_a_change_of_the_opening_balance_puts_the_previous_figure_back(
    api: TestClient,
) -> None:
    changed = api.patch(
        f"/api/accounts/{cash(api)['id']}", json={"opening_balance_cents": 5037}
    ).json()

    undone = api.post(f"/api/changes/{changed['change_id']}/undo")

    assert undone.status_code == 200
    assert cash(api)["opening_balance_cents"] == 5000


def test_an_account_is_added_and_its_creation_undone(api: TestClient) -> None:
    added = api.post(
        "/api/accounts",
        json={
            "name": "Ahorro",
            "kind": "bank",
            "bank": "ahorrobank",
            "start_date": "2026-11-01",
            "opening_balance_cents": 25000,
        },
    )

    assert added.status_code == 200
    assert api.get("/api/accounts").json()["accounts"][-1]["balance_cents"] == 25000
    assert api.post(f"/api/changes/{added.json()['change_id']}/undo").status_code == 200
    assert "Ahorro" not in [
        a["name"] for a in api.get("/api/accounts").json()["accounts"]
    ]


def test_an_account_that_a_movement_uses_cannot_have_its_creation_undone(
    api: TestClient,
) -> None:
    added = api.post(
        "/api/accounts",
        json={"name": "Ahorro", "kind": "bank", "start_date": "2026-11-01"},
    ).json()
    api.post(
        "/api/movements",
        json={"account": "Ahorro", "amount_cents": -100, "date": "2026-11-02"},
    )

    answer = api.post(f"/api/changes/{added['change_id']}/undo")

    assert answer.status_code == 409
    assert "Ahorro" in [a["name"] for a in api.get("/api/accounts").json()["accounts"]]


def test_a_change_to_an_account_is_not_undone_over_a_later_one(api: TestClient) -> None:
    path = f"/api/accounts/{cash(api)['id']}"
    first = api.patch(path, json={"opening_balance_cents": 6000}).json()
    api.patch(path, json={"opening_balance_cents": 7000})

    answer = api.post(f"/api/changes/{first['change_id']}/undo")

    assert answer.status_code == 409
    assert cash(api)["opening_balance_cents"] == 7000


def test_a_name_or_a_bank_another_account_has_is_refused(api: TestClient) -> None:
    taken_name = api.patch(
        f"/api/accounts/{cash(api)['id']}", json={"name": "openbank"}
    )
    taken_bank = api.post(
        "/api/accounts",
        json={
            "name": "Otro",
            "kind": "bank",
            "bank": "openbank",
            "start_date": "2026-11-01",
        },
    )

    assert [taken_name.status_code, taken_bank.status_code] == [409, 409]
    assert taken_name.json() == {"detail": "Ya hay una cuenta con ese nombre."}


def test_a_second_cash_or_investments_account_is_refused(api: TestClient) -> None:
    for kind in ("cash", "investments"):
        added = api.post(
            "/api/accounts",
            json={"name": f"Otra {kind}", "kind": kind, "start_date": "2026-11-01"},
        )

        assert added.status_code == 409
    changed = api.patch("/api/accounts/1", json={"kind": "cash", "bank": None})
    assert changed.status_code == 409


def test_an_account_that_does_not_exist_is_a_404(api: TestClient) -> None:
    assert api.patch("/api/accounts/999", json={"name": "X"}).status_code == 404
