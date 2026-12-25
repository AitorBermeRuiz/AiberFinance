from pathlib import Path

import pytest
from conftest import CAPTURE_TOKEN
from fastapi.testclient import TestClient

from aiberfinance.api import app_from_env

COMMIT = "0123456789abcdef0123456789abcdef01234567"


@pytest.fixture(autouse=True)
def environment(store_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AIBERFINANCE_STORE", str(store_path))
    monkeypatch.setenv("AIBERFINANCE_CAPTURE_TOKEN", CAPTURE_TOKEN)


def test_the_service_answers_the_commit_its_image_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AIBERFINANCE_COMMIT", COMMIT)

    with TestClient(app_from_env()) as api:
        answer = api.get("/api/deploy")

    assert answer.status_code == 200
    assert answer.json() == {"commit": COMMIT}


@pytest.mark.parametrize("unset", [None, ""])
def test_a_service_run_from_source_names_no_commit(
    unset: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("AIBERFINANCE_COMMIT", raising=False)
    if unset is not None:  # an image built without naming its commit
        monkeypatch.setenv("AIBERFINANCE_COMMIT", unset)

    with TestClient(app_from_env()) as api:
        assert api.get("/api/deploy").json() == {"commit": None}
