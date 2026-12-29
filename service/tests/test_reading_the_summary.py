from typing import Any

import test_measuring_the_flat_apart_from_the_month as flat_apart
from conftest import BIZUM_RECEIVED
from fastapi.testclient import TestClient
from test_measuring_the_flat_apart_from_the_month import in_category, month
from test_proposing_an_incoming_payment import Capture, purchase

api = flat_apart.api  # its fixture: the demo with the flat's category and Fianza


def summary(api: TestClient, of: str) -> dict[str, Any]:
    answer = api.get("/api/summary", params={"month": of})
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body


def test_the_categories_leave_out_the_flat_and_what_counts_in_nothing(
    api: TestClient, capture: Capture
) -> None:
    in_category(api, capture, "210,00", "AYUNTAMIENTO EJEMPLO ES", "Piso")
    in_category(api, capture, "300,00", "INMOBILIARIA EJEMPLO ES", "Fianza")
    in_category(api, capture, "12,40", "LIBRERIA EJEMPLO ES", "Formación")

    spent = {
        c["category"]: c["spent_cents"] for c in summary(api, "2026-11")["categories"]
    }

    assert "Piso" not in spent and "Fianza" not in spent
    assert sum(spent.values()) == month(api)["expenses_cents"] == 1240


def test_the_days_add_up_net_of_a_later_refund_on_the_expenses_date(
    api: TestClient, capture: Capture
) -> None:
    purchase(capture, "03/10", "12,40", "LIBRERIA EJEMPLO ES")
    purchase(capture, "25/10", "40,10", "RESTAURANTE EJEMPLO ES")
    # 5 November: 25,00 back of the dinner
    capture(BIZUM_RECEIVED.replace("Cena", "Restaurante"))

    days = {d["date"]: d["spent_cents"] for d in summary(api, "2026-10")["days"]}

    assert days["2026-10-02"] == 0
    assert days["2026-10-03"] == days["2026-10-24"] == 1240
    assert days["2026-10-25"] == days["2026-10-31"] == 1240 + 1510


def test_the_month_in_progress_stops_at_today(api: TestClient) -> None:
    november = [d["date"] for d in summary(api, "2026-11")["days"]]

    assert november == [f"2026-11-0{day}" for day in range(1, 6)]
    assert len(summary(api, "2026-10")["days"]) == 31
    assert summary(api, "2026-12")["days"] == []


def test_each_month_of_the_year_has_that_months_totals(
    api: TestClient, capture: Capture
) -> None:
    income = capture(BIZUM_RECEIVED).json()["movement_id"]  # 25,00 in Otros ingresos
    api.post(f"/api/movements/{income}/confirm")  # else the next expense claims it
    in_category(api, capture, "210,00", "AYUNTAMIENTO EJEMPLO ES", "Piso")
    in_category(api, capture, "12,40", "LIBRERIA EJEMPLO ES", "Formación")
    purchase(capture, "17/10", "43,85", "RESTAURANTE EJEMPLO ES")

    year = summary(api, "2026-10")["year"]
    totals = month(api)

    assert [y["month"] for y in year] == [f"2026-{m:02}" for m in range(1, 12)]
    assert year[-1] == totals | {"partial": True, "sheets": False}
    assert totals["income_cents"] == 2500 - 21000
    assert year[9] == {
        "month": "2026-10",
        "expenses_cents": 4385,
        "income_cents": 0,
        "partial": False,
        "sheets": False,
    }
    assert [y["partial"] for y in year[:-1]] == [False] * 10
    assert summary(api, "2027-01")["year"] == []


def test_a_month_written_wrong_is_refused_and_changes_nothing(
    api: TestClient, capture: Capture
) -> None:
    purchase(capture, "04/11", "17,30", "LIBRERIA EJEMPLO ES")
    inbox, changes = api.get("/api/inbox").json(), api.get("/api/changes").json()

    for wrong in ("2026-13", "noviembre", "0000-01"):
        answer = api.get("/api/summary", params={"month": wrong})
        assert answer.status_code == 422
        assert answer.json() == {"detail": "Petición no válida en: query.month."}

    assert api.get("/api/inbox").json() == inbox
    assert api.get("/api/changes").json() == changes
