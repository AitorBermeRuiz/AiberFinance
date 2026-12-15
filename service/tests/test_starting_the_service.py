from pathlib import Path

import pytest
from conftest import CAPTURE_TOKEN, DEMO_STARTUP_DATA
from fastapi.testclient import TestClient

from aiberfinance.api import app_from_env, create_app


def test_a_fresh_store_answers_an_empty_inbox(
    api: TestClient, store_path: Path
) -> None:
    response = api.get("/api/inbox")

    assert response.status_code == 200
    assert response.json() == {"count": 0, "movements": [], "same_as": []}
    assert store_path.exists()


def test_start_up_data_ending_in_a_comment_still_builds_the_store(
    store_path: Path, tmp_path: Path
) -> None:
    startup = tmp_path / "startup.sql"
    startup.write_text(
        "INSERT INTO account (name, kind, start_date) VALUES "
        "('Efectivo', 'cash', '2026-11-01'); -- the last line, with no newline",
        encoding="utf-8",
    )

    with TestClient(
        create_app(store_path, capture_token="test-capture-token", startup_data=startup)
    ) as api:
        response = api.get("/api/inbox")

    assert response.json() == {"count": 0, "movements": [], "same_as": []}


def test_an_existing_store_opens_without_changing_its_data(store_path: Path) -> None:
    with TestClient(create_app(store_path, capture_token="test-capture-token")):
        pass
    before = store_path.read_bytes()

    with TestClient(
        create_app(store_path, capture_token="test-capture-token")
    ) as second_run:
        response = second_run.get("/api/inbox")

    assert response.json() == {"count": 0, "movements": [], "same_as": []}
    assert store_path.read_bytes() == before


def test_the_environment_names_the_store_and_its_start_up_data(
    store_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The way the deployed service starts: uvicorn's factory reads the environment.
    monkeypatch.setenv("AIBERFINANCE_STORE", str(store_path))
    monkeypatch.setenv("AIBERFINANCE_CAPTURE_TOKEN", CAPTURE_TOKEN)
    monkeypatch.setenv("AIBERFINANCE_STARTUP_DATA", str(DEMO_STARTUP_DATA))

    with TestClient(app_from_env()) as api:
        budget = api.get("/api/budget").json()

    assert store_path.exists()
    # Otros comes with the schema; Alimentación only with the start-up data.
    assert "Alimentación" in [row["category"] for row in budget["categories"]]
