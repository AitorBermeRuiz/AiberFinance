from fastapi.testclient import TestClient


def test_the_accounts_come_with_their_names_and_kinds_only(api: TestClient) -> None:
    answer = api.get("/api/accounts")

    assert answer.status_code == 200
    assert answer.json() == {
        "accounts": [
            {"name": "Openbank", "kind": "bank"},
            {"name": "CaixaBank", "kind": "bank"},
            {"name": "Efectivo", "kind": "cash"},
            {"name": "Inversiones", "kind": "investments"},
        ]
    }
