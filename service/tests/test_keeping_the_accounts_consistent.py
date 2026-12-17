from typing import Any

from fastapi.testclient import TestClient


def account(api: TestClient, name: str) -> dict[str, Any]:
    accounts = api.get("/api/accounts").json()["accounts"]
    return next(a for a in accounts if a["name"] == name)


def bank(api: TestClient, name: str, bank: str | None) -> Any:
    return api.post(
        "/api/accounts",
        json={"name": name, "kind": "bank", "bank": bank, "start_date": "2026-11-01"},
    )


def test_the_cash_and_investments_accounts_cannot_become_another_kind(
    api: TestClient,
) -> None:
    for name in ("Efectivo", "Inversiones"):
        answer = api.patch(
            f"/api/accounts/{account(api, name)['id']}", json={"kind": "bank"}
        )

        assert answer.status_code == 409
        assert account(api, name)["kind"] != "bank"


def test_undoing_an_edit_that_would_give_two_accounts_one_bank_is_refused(
    api: TestClient,
) -> None:
    openbank = account(api, "Openbank")["id"]
    edit = api.patch(f"/api/accounts/{openbank}", json={"bank": "otrobanco"}).json()
    assert bank(api, "Nueva", "openbank").status_code == 200

    answer = api.post(f"/api/changes/{edit['change_id']}/undo")

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "No se puede deshacer: ya hay otra cuenta de ese banco."
    }
    assert account(api, "Openbank")["bank"] == "otrobanco"


def test_undoing_a_rename_onto_a_name_taken_since_says_so(api: TestClient) -> None:
    caixa = account(api, "CaixaBank")["id"]
    edit = api.patch(f"/api/accounts/{caixa}", json={"name": "Caja"}).json()
    assert bank(api, "caixabank", None).status_code == 200  # any case

    answer = api.post(f"/api/changes/{edit['change_id']}/undo")

    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "No se puede deshacer: ya hay otra cuenta con ese nombre."
    }


def test_a_bank_belongs_to_bank_accounts_only(api: TestClient) -> None:
    cash = account(api, "Efectivo")["id"]

    assert (
        api.patch(f"/api/accounts/{cash}", json={"bank": "openbank"}).status_code == 409
    )
    assert (
        api.post(
            "/api/accounts",
            json={
                "name": "X",
                "kind": "investments",
                "bank": "x",
                "start_date": "2026-11-01",
            },
        ).status_code
        == 409
    )


def test_a_name_is_kept_without_its_surrounding_spaces(api: TestClient) -> None:
    assert bank(api, "  Ahorro ", None).status_code == 200
    assert account(api, "Ahorro")
    cash = account(api, "Efectivo")["id"]

    assert (
        api.patch(f"/api/accounts/{cash}", json={"name": " Ahorro"}).status_code == 409
    )
    api.patch(f"/api/accounts/{cash}", json={"name": " Caja "})
    assert account(api, "Caja")
