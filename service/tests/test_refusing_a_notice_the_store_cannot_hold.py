from collections.abc import Callable
from pathlib import Path

import httpx2
import pytest
from conftest import (
    NOW,
)
from fastapi.testclient import TestClient

from aiberfinance.store import Store

Capture = Callable[..., httpx2.Response]


@pytest.mark.parametrize(
    ("amount_cents", "category"),
    [
        (-500, "No existe"),
        (500, "Otros"),  # an income in an expense category
        (-500, "Otros ingresos"),  # and the other way round
    ],
)
def test_a_movement_in_a_category_the_store_lacks_is_refused_and_stores_nothing(
    api: TestClient, store_path: Path, amount_cents: int, category: str
) -> None:
    with pytest.raises(LookupError):
        Store(store_path).add_movement(
            account_id=1,
            card_id=None,
            day=NOW.date(),
            time=None,
            amount_cents=amount_cents,
            source="manual",
            merchant="BAR EJEMPLO ES",
            category=category,
            basis="fallback",
            status="pending",
            created_at=NOW,
        )

    assert api.get("/api/inbox").json()["count"] == 0


def test_a_malformed_notice_is_refused_with_a_spanish_sentence(
    capture: Capture,
) -> None:
    answer = capture("")

    assert answer.status_code == 422
    assert answer.json() == {"detail": "Petición no válida en: body.raw_text."}
