from typing import Any

from fastapi.testclient import TestClient

# The owner's own figures for the flat (capital, deposit held, loan balance): written by
# hand, never computed, and in no month's total. One never written reads null.


def flat(api: TestClient) -> dict[str, Any]:
    assets: list[dict[str, Any]] = api.get("/api/assets").json()["assets"]
    return next(a for a in assets if a["fixed"])


def put_balance(api: TestClient, day: str, cents: int) -> Any:
    return api.put(
        f"/api/assets/{flat(api)['id']}/loan-balances/{day}",
        json={"amount_cents": cents},
    )


def test_on_a_new_store_none_of_the_three_is_written(api: TestClient) -> None:
    piso = flat(api)

    assert piso["capital_cents"] is None
    assert piso["deposit_cents"] is None
    assert piso["loan_balances"] == []
    assert piso["repaid"] is None


def test_the_capital_and_the_deposit_are_written_and_undone(api: TestClient) -> None:
    answer = api.patch(
        f"/api/assets/{flat(api)['id']}",
        json={"capital_cents": 2_341_800, "deposit_cents": 127_000},
    )

    assert answer.status_code == 200
    assert answer.json()["summary"] == (
        "Piso Ejemplo: lo puesto, 23.418,00 €; fianza guardada, 1.270,00 €."
    )
    assert flat(api)["capital_cents"] == 2_341_800
    assert flat(api)["deposit_cents"] == 127_000

    api.post(f"/api/changes/{answer.json()['change_id']}/undo")

    assert flat(api)["capital_cents"] is None
    assert flat(api)["deposit_cents"] is None


def test_a_figure_not_given_is_kept_and_a_null_clears_it(api: TestClient) -> None:
    asset = f"/api/assets/{flat(api)['id']}"
    api.patch(asset, json={"capital_cents": 100, "deposit_cents": 200})

    api.patch(asset, json={"capital_cents": 300})
    assert (flat(api)["capital_cents"], flat(api)["deposit_cents"]) == (300, 200)

    api.patch(asset, json={"deposit_cents": None})
    assert (flat(api)["capital_cents"], flat(api)["deposit_cents"]) == (300, None)


def test_two_loan_balances_say_how_much_was_paid_back_between_them(
    api: TestClient,
) -> None:
    put_balance(api, "2026-09-01", 5_987_791)
    answer = put_balance(api, "2026-03-01", 6_120_433)

    assert answer.status_code == 200
    assert answer.json()["summary"] == (
        "Piso Ejemplo: deuda del préstamo el 2026-03-01, 61.204,33 €."
    )
    assert flat(api)["loan_balances"] == [
        {"date": "2026-03-01", "amount_cents": 6_120_433},
        {"date": "2026-09-01", "amount_cents": 5_987_791},
    ]
    assert flat(api)["repaid"] == {"since": "2026-03-01", "cents": 132_642}


def test_one_loan_balance_alone_pays_nothing_back(api: TestClient) -> None:
    put_balance(api, "2026-03-01", 6_120_433)

    assert flat(api)["repaid"] is None


def test_a_loan_balance_for_a_date_that_has_one_replaces_it_and_undo_puts_it_back(
    api: TestClient,
) -> None:
    put_balance(api, "2026-03-01", 6_120_433)
    replaced = put_balance(api, "2026-03-01", 6_000_000)

    assert flat(api)["loan_balances"] == [
        {"date": "2026-03-01", "amount_cents": 6_000_000}
    ]

    api.post(f"/api/changes/{replaced.json()['change_id']}/undo")

    assert flat(api)["loan_balances"] == [
        {"date": "2026-03-01", "amount_cents": 6_120_433}
    ]


def test_undoing_a_new_loan_balance_takes_it_away(api: TestClient) -> None:
    written = put_balance(api, "2026-03-01", 6_120_433)

    api.post(f"/api/changes/{written.json()['change_id']}/undo")

    assert flat(api)["loan_balances"] == []


def test_an_undo_is_refused_once_a_later_change_wrote_the_same_figure(
    api: TestClient,
) -> None:
    first = put_balance(api, "2026-03-01", 6_120_433)
    put_balance(api, "2026-03-01", 6_000_000)

    answer = api.post(f"/api/changes/{first.json()['change_id']}/undo")

    assert answer.status_code == 409
    assert flat(api)["loan_balances"][0]["amount_cents"] == 6_000_000


def test_no_month_figure_changes_when_the_three_are_written(api: TestClient) -> None:
    asset = f"/api/assets/{flat(api)['id']}"
    reads = [
        "/api/summary?month=2026-11",
        "/api/budget?month=2026-11",
        f"{asset}/month?month=2026-11",
        f"{asset}/year?year=2026",
    ]
    before = [api.get(read).json() for read in reads]

    api.patch(asset, json={"capital_cents": 2_341_800, "deposit_cents": 127_000})
    put_balance(api, "2026-03-01", 6_120_433)

    assert [api.get(read).json() for read in reads] == before


def test_a_figure_that_cannot_be_kept_is_refused(api: TestClient) -> None:
    asset = f"/api/assets/{flat(api)['id']}"

    assert api.patch(asset, json={"capital_cents": -1}).status_code == 422
    assert api.patch(asset, json={"name": "Otro"}).status_code == 422
    assert api.patch("/api/assets/99", json={"capital_cents": 1}).status_code == 404
    assert (
        api.put(
            f"{asset}/loan-balances/2026-02-30", json={"amount_cents": 1}
        ).status_code
        == 422
    )
    assert (
        api.put(
            "/api/assets/99/loan-balances/2026-03-01", json={"amount_cents": 1}
        ).status_code
        == 404
    )


def test_a_write_that_changes_nothing_is_refused_and_logs_no_change(
    api: TestClient,
) -> None:
    asset = f"/api/assets/{flat(api)['id']}"
    real = api.patch(asset, json={"capital_cents": 100})
    changes = api.get("/api/changes").json()

    for body in ({}, {"capital_cents": 100}):
        assert api.patch(asset, json=body).status_code == 422

    assert api.get("/api/changes").json() == changes
    assert api.post(f"/api/changes/{real.json()['change_id']}/undo").status_code == 200


def test_a_loan_balance_for_a_day_still_to_come_is_refused(api: TestClient) -> None:
    # The test clock stands on 2026-11-05.
    assert put_balance(api, "2026-11-06", 1).status_code == 422
    assert put_balance(api, "2026-11-05", 1).status_code == 200
    assert [b["date"] for b in flat(api)["loan_balances"]] == ["2026-11-05"]


def test_a_loan_balance_that_rose_reads_as_a_negative_repayment(
    api: TestClient,
) -> None:
    put_balance(api, "2026-03-01", 100_000)
    put_balance(api, "2026-09-01", 150_000)

    assert flat(api)["repaid"] == {"since": "2026-03-01", "cents": -50_000}
