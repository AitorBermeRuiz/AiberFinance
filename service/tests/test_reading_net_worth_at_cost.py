"""Net worth at cost on the annual Summary: what the store already says, at each year's
end (or today for the year in progress), adding up from its parts."""

from typing import Any

from conftest import NOW, Clock
from fastapi.testclient import TestClient


def net_worth(api: TestClient) -> list[dict[str, Any]]:
    answer = api.get("/api/net-worth")
    assert answer.status_code == 200, answer.text
    years: list[dict[str, Any]] = answer.json()["years"]
    return years


def parts(year: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {p["name"]: p for p in year["parts"]}


def flat_id(api: TestClient) -> int:
    assets = api.get("/api/assets").json()["assets"]
    return int(next(a for a in assets if a["fixed"])["id"])


def cash(api: TestClient, day: str, cents: int) -> None:
    api.post(
        "/api/movements",
        json={"account": "Efectivo", "amount_cents": cents, "date": day},
    )


def test_each_account_counts_with_its_balance_and_the_total_adds_up_its_parts(
    api: TestClient,
) -> None:
    cash(api, "2026-11-04", -1240)

    year = net_worth(api)[-1]

    assert year["year"] == 2026 and year["in_progress"] is True
    assert year["as_of"] == "2026-11-05"  # today, on the service's clock
    by_name = parts(year)
    assert by_name["Openbank"]["cents"] == 150000
    assert by_name["Efectivo"]["cents"] == 5000 - 1240
    assert year["total_cents"] == sum(
        p["cents"] for p in year["parts"] if p["cents"] is not None
    )


def test_the_investments_account_is_the_investments_part_not_an_extra_one(
    api: TestClient,
) -> None:
    year = net_worth(api)[-1]

    assert [p["kind"] for p in year["parts"]].count("investments") == 1
    assert parts(year)["Inversiones"]["kind"] == "investments"


def test_the_flats_capital_and_loan_are_sin_apuntar_until_written_never_zero(
    api: TestClient,
) -> None:
    year = net_worth(api)[-1]

    assert parts(year)["Piso: lo puesto"]["cents"] is None
    assert parts(year)["Piso: lo puesto"]["missing"] == "unwritten"
    assert parts(year)["Piso: préstamo amortizado"]["missing"] == "unwritten"
    assert year["total_cents"] == sum(
        p["cents"]
        for p in year["parts"]
        if p["kind"] in ("bank", "cash", "investments")
    )


def test_the_capital_and_the_loan_paid_back_count_once_written(
    api: TestClient, clock: Clock
) -> None:
    flat = flat_id(api)
    api.patch(f"/api/assets/{flat}", json={"capital_cents": 4_137_015})
    api.put(
        f"/api/assets/{flat}/loan-balances/2026-03-01",
        json={"amount_cents": 12_840_000},
    )
    api.put(
        f"/api/assets/{flat}/loan-balances/2026-11-02",
        json={"amount_cents": 11_986_244},
    )
    cash(api, "2026-11-04", -100)  # 2026 is a year with movements
    clock.now = NOW.replace(year=2027, month=2, day=1)

    closed = next(y for y in net_worth(api) if y["year"] == 2026)

    assert closed["in_progress"] is False and closed["as_of"] == "2026-12-31"
    assert parts(closed)["Piso: lo puesto"]["cents"] == 4_137_015
    assert (
        parts(closed)["Piso: préstamo amortizado"]["cents"] == 12_840_000 - 11_986_244
    )


def test_the_loan_is_read_up_to_the_date_and_unwritten_before_its_first_entry(
    api: TestClient, clock: Clock
) -> None:
    flat = flat_id(api)
    clock.now = NOW.replace(
        year=2027, month=2, day=1
    )  # a balance cannot be dated ahead
    api.put(
        f"/api/assets/{flat}/loan-balances/2026-03-01",
        json={"amount_cents": 12_840_000},
    )
    api.put(
        f"/api/assets/{flat}/loan-balances/2027-01-10",
        json={"amount_cents": 12_000_000},
    )
    cash(api, "2025-06-01", -100)  # 2025 and 2026 are years with movements
    cash(api, "2026-11-04", -100)
    clock.now = NOW.replace(year=2027, month=2, day=1)

    by_year = {y["year"]: parts(y)["Piso: préstamo amortizado"] for y in net_worth(api)}

    assert by_year[2025]["missing"] == "unwritten"
    assert by_year[2026]["cents"] == 0  # one entry up to 31/12/2026: nothing yet repaid
    assert by_year[2027]["cents"] == 840_000


def test_an_account_is_not_known_before_its_start_date_and_says_when_it_starts(
    api: TestClient,
) -> None:
    cash(api, "2025-06-01", -100)  # a year before every account starts

    year = next(y for y in net_worth(api) if y["year"] == 2025)

    assert parts(year)["Openbank"]["cents"] is None
    assert parts(year)["Openbank"]["missing"] == "before_start"
    assert parts(year)["Openbank"]["start_date"] == "2026-11-01"
    assert year["total_cents"] == 0


def test_the_flat_and_the_investments_value_are_not_part_of_the_total_and_say_where_they_wait(
    api: TestClient,
) -> None:
    year = net_worth(api)[-1]

    assert year["missing_values"] == ["flat_value", "investments_value"]
