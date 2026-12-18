from fastapi.testclient import TestClient


def test_the_assets_come_by_name_with_their_ids(api: TestClient) -> None:
    answer = api.get("/api/assets")

    assert answer.status_code == 200
    assert answer.json() == {
        "assets": [
            {
                "id": 1,
                "name": "Piso Ejemplo",
                "fixed": True,
                "capital_cents": None,
                "deposit_cents": None,
                "loan_balances": [],
                "repaid": None,
            }
        ]
    }
