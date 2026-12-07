from pathlib import Path

from fastapi.testclient import TestClient

from aiberfinance.api import create_app


def test_a_fresh_store_answers_an_empty_inbox(
    api: TestClient, store_path: Path
) -> None:
    response = api.get("/api/inbox")

    assert response.status_code == 200
    assert response.json() == {"count": 0, "movements": []}
    assert store_path.exists()


def test_an_existing_store_opens_without_changing_its_data(store_path: Path) -> None:
    with TestClient(create_app(store_path, capture_token="test-capture-token")):
        pass
    before = store_path.read_bytes()

    with TestClient(
        create_app(store_path, capture_token="test-capture-token")
    ) as second_run:
        response = second_run.get("/api/inbox")

    assert response.json() == {"count": 0, "movements": []}
    assert store_path.read_bytes() == before
