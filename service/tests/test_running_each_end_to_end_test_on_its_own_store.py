"""The end-to-end suite's service: each test's run is a fresh copy of the demo store on
the suite's fixed day, and a request names its run or is refused."""

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import pytest
from conftest import CAPTURE_TOKEN, CARD_PURCHASE, DEMO_STARTUP_DATA, NOW
from e2e import Runs
from fastapi.testclient import TestClient

from aiberfinance.store import Store


def demo_store(folder: Path) -> Path:
    demo = folder / "demo.db"
    Store(demo).open(DEMO_STARTUP_DATA)
    return demo


@pytest.fixture
def service(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(Runs(demo_store(tmp_path), NOW, CAPTURE_TOKEN)) as client:
        yield client


def capture(service: TestClient, run: str) -> None:
    answer = service.post(
        "/api/capture/notices",
        json={"source": "openbank", "raw_text": CARD_PURCHASE},
        headers={"X-E2E-Run": run, "X-Api-Token": CAPTURE_TOKEN},
    )
    assert answer.json()["status"] == "created"


def pending(service: TestClient, run: str) -> int:
    inbox = service.get("/api/inbox", headers={"X-E2E-Run": run}).json()
    return len(inbox["movements"])


def test_a_run_sees_only_what_it_wrote(service: TestClient) -> None:
    assert service.put("/e2e/runs/a").status_code == 204
    assert service.put("/e2e/runs/b").status_code == 204

    capture(service, "a")

    assert (pending(service, "a"), pending(service, "b")) == (1, 0)


def test_a_run_reopened_starts_again_from_the_demo_store(service: TestClient) -> None:
    service.put("/e2e/runs/a")
    capture(service, "a")
    assert service.delete("/e2e/runs/a").status_code == 204

    assert service.put("/e2e/runs/a").status_code == 204
    assert pending(service, "a") == 0


def test_a_run_starts_on_the_suites_day(tmp_path: Path) -> None:
    start = datetime.fromisoformat("2025-02-03T09:00:00+01:00")
    with TestClient(Runs(demo_store(tmp_path), start, CAPTURE_TOKEN)) as service:
        service.put("/e2e/runs/a")

        budget = service.get("/api/budget", headers={"X-E2E-Run": "a"}).json()

    assert budget["month"] == "2025-02"


def test_a_request_without_an_open_run_is_refused(service: TestClient) -> None:
    unnamed = service.get("/api/inbox")
    unknown = service.get("/api/inbox", headers={"X-E2E-Run": "never-opened"})

    assert (unnamed.status_code, unnamed.text) == (
        400,
        "No end-to-end run named '' is open.",
    )
    assert (unknown.status_code, unknown.text) == (
        400,
        "No end-to-end run named 'never-opened' is open.",
    )


def test_a_run_opened_twice_or_closed_unopened_is_refused(service: TestClient) -> None:
    service.put("/e2e/runs/a")

    assert service.put("/e2e/runs/a").status_code == 409
    assert service.delete("/e2e/runs/b").status_code == 409
