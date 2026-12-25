import hashlib
from collections.abc import Iterator
from pathlib import Path

import pytest
from conftest import CAPTURE_TOKEN, FakePush, device
from fastapi.testclient import TestClient

from aiberfinance.api import create_app


@pytest.fixture
def service(store_path: Path) -> Iterator[TestClient]:
    with TestClient(
        create_app(store_path, capture_token=CAPTURE_TOKEN, push=FakePush())
    ) as api:
        yield api


def _id(name: str) -> str:
    return hashlib.sha256(device(name)["endpoint"].encode()).hexdigest()


def test_each_device_registers_and_unregisters_itself(service: TestClient) -> None:
    assert service.get("/api/reminders").json() == {
        "public_key": "made-up-public-key",
        "devices": [],
    }
    service.post("/api/reminders/devices", json=device("iphone"))
    both = service.post("/api/reminders/devices", json=device("mac"))
    assert both.status_code == 200
    assert both.json()["devices"] == [_id("iphone"), _id("mac")]

    left = service.delete(f"/api/reminders/devices/{_id('iphone')}")

    assert left.status_code == 200
    assert left.json()["devices"] == [_id("mac")]
    assert service.get("/api/reminders").json() == left.json()


def test_a_device_registered_again_is_one(service: TestClient) -> None:
    service.post("/api/reminders/devices", json=device())
    again = service.post("/api/reminders/devices", json=device() | {"auth": "B" * 22})
    assert again.json()["devices"] == [_id("iphone")]


def test_a_device_already_gone_unregisters_all_the_same(service: TestClient) -> None:
    answer = service.delete(f"/api/reminders/devices/{_id('iphone')}")
    assert answer.status_code == 200
    assert answer.json()["devices"] == []


def test_no_answer_shows_what_could_send_to_a_device(service: TestClient) -> None:
    service.post("/api/reminders/devices", json=device())
    shown = service.get("/api/reminders").text
    for secret in device().values():
        assert secret not in shown


@pytest.mark.parametrize(
    "wrong",
    [
        {"endpoint": "http://web.push.apple.com/iphone"},
        {"endpoint": "https://127.0.0.1/iphone"},
        {"endpoint": "https://storage.googleapis.com/iphone"},
        {"endpoint": "https://push.apple.com.example.com/iphone"},
        {"endpoint": "https://example.com@web.push.apple.com/iphone"},
        {"endpoint": "https://web.push.apple.com:8443/iphone"},
        {"p256dh": "short"},
        {"auth": "short"},
    ],
)
def test_only_what_a_browser_gives_is_registered(
    service: TestClient, wrong: dict[str, str]
) -> None:
    answer = service.post("/api/reminders/devices", json=device() | wrong)
    assert answer.status_code == 422
    assert service.get("/api/reminders").json()["devices"] == []


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://fcm.googleapis.com/fcm/send/abc:APA91b",
        "https://web.push.apple.com/abc",
        "https://updates.push.services.mozilla.com/wpush/v2/abc",
        "https://wns2-par02p.notify.windows.com/w/?token=abc%3d",
    ],
)
def test_every_browser_can_register(service: TestClient, endpoint: str) -> None:
    answer = service.post(
        "/api/reminders/devices", json=device() | {"endpoint": endpoint}
    )
    assert answer.status_code == 200, answer.text


def test_without_keys_no_device_registers_and_the_service_says_why(
    api: TestClient,
) -> None:
    assert api.get("/api/reminders").json() == {"public_key": None, "devices": []}
    answer = api.post("/api/reminders/devices", json=device())
    assert answer.status_code == 409
    assert answer.json() == {
        "detail": "Los recordatorios están apagados: falta su clave."
    }
