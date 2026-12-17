import pytest
from conftest import (
    CARD_PURCHASE,
)
from fastapi.testclient import TestClient


@pytest.mark.parametrize("headers", [{}, {"X-Api-Token": "wrong-token"}])
def test_a_notice_without_the_right_token_is_refused_and_stores_nothing(
    api: TestClient, headers: dict[str, str]
) -> None:
    answer = api.post(
        "/api/capture/notices",
        json={"source": "openbank", "raw_text": CARD_PURCHASE},
        headers=headers,
    )

    assert answer.status_code == 401
    assert api.get("/api/inbox").json()["count"] == 0


def test_a_caller_without_the_token_learns_nothing_about_the_body(
    api: TestClient,
) -> None:
    answer = api.post("/api/capture/notices", json={"text": "not a notice"})

    assert answer.status_code == 401
    assert answer.json() == {"detail": "Falta el token de captura o no es el correcto."}


def test_a_caller_without_the_token_learns_nothing_from_a_body_that_is_not_json(
    api: TestClient,
) -> None:
    answer = api.post(
        "/api/capture/notices",
        content="{not json",
        headers={"Content-Type": "application/json"},
    )

    assert answer.status_code == 401
