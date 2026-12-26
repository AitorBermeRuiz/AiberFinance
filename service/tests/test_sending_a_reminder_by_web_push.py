"""The real push sender, against a made-up push service on this machine."""

import base64
import json
import subprocess
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import http_ece  # type: ignore[import-untyped]
import pytest
from conftest import CAPTURE_TOKEN
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient

from aiberfinance.api import app_from_env
from aiberfinance.reminders.port import DeviceExpired, PushDevice, PushFailed
from aiberfinance.reminders.web_push import WebPush

BROWSER_KEY = ec.generate_private_key(ec.SECP256R1())
AUTH = b"sixteen bytes ok"


def _base64url(content: bytes) -> str:
    return base64.urlsafe_b64encode(content).rstrip(b"=").decode()


def _new_key() -> str:
    made = subprocess.run(
        [sys.executable, "-m", "aiberfinance.reminders"],
        capture_output=True,
        check=True,
        text=True,
        encoding="utf-8",
    )
    name, _, key = made.stdout.strip().partition("=")
    assert name == "AIBERFINANCE_PUSH_PRIVATE_KEY"
    return key


class PushService(HTTPServer):
    status = 201
    received: list[tuple[dict[str, str], bytes]]


class _Handler(BaseHTTPRequestHandler):
    server: PushService

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers["Content-Length"]))
        headers = {name.lower(): value for name, value in self.headers.items()}
        self.server.received.append((headers, body))
        self.send_response(self.server.status)
        self.send_header("Location", "/elsewhere")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def push_service() -> Iterator[PushService]:
    with PushService(("127.0.0.1", 0), _Handler) as server:
        server.received = []
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        yield server
        server.shutdown()
        thread.join()


@pytest.fixture
def browser(push_service: PushService) -> PushDevice:
    point = BROWSER_KEY.public_key().public_bytes(
        Encoding.X962, PublicFormat.UncompressedPoint
    )
    return PushDevice(
        endpoint=f"http://127.0.0.1:{push_service.server_port}/a-device",
        p256dh=_base64url(point),
        auth=_base64url(AUTH),
    )


def test_the_browser_reads_the_number_and_nothing_else(
    push_service: PushService, browser: PushDevice
) -> None:
    sender = WebPush(_new_key(), "ana@example.com")

    sender.send(browser, 3)

    [(headers, body)] = push_service.received
    read = http_ece.decrypt(
        body, private_key=BROWSER_KEY, auth_secret=AUTH, version="aes128gcm"
    )
    assert json.loads(read) == {"count": 3}
    assert b"count" not in body
    assert int(headers["ttl"]) > 0
    # Signed with the key the browser registered with.
    assert headers["authorization"].endswith(f"k={sender.public_key}")


@pytest.mark.parametrize("status", [404, 410])
def test_a_device_the_push_service_no_longer_knows_has_expired(
    push_service: PushService, browser: PushDevice, status: int
) -> None:
    push_service.status = status
    with pytest.raises(DeviceExpired):
        WebPush(_new_key(), "ana@example.com").send(browser, 1)


@pytest.mark.parametrize("status", [307, 403, 500])
def test_any_other_refusal_is_a_failure_that_does_not_name_the_device(
    push_service: PushService, browser: PushDevice, status: int
) -> None:
    push_service.status = status
    with pytest.raises(PushFailed) as failed:
        WebPush(_new_key(), "ana@example.com").send(browser, 1)
    assert "a-device" not in str(failed.value)
    assert len(push_service.received) == 1  # and no redirect is followed


def test_the_environment_turns_the_reminders_on(
    store_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AIBERFINANCE_STORE", str(store_path))
    monkeypatch.setenv("AIBERFINANCE_CAPTURE_TOKEN", CAPTURE_TOKEN)
    monkeypatch.setenv("AIBERFINANCE_PUSH_PRIVATE_KEY", key := _new_key())
    monkeypatch.setenv("AIBERFINANCE_PUSH_CONTACT", "ana@example.com")
    with TestClient(app_from_env()) as service:
        shown = service.get("/api/reminders").json()["public_key"]
    assert shown == WebPush(key, "ana@example.com").public_key
    # An uncompressed point of the curve, as the browsers take it.
    assert len(base64.urlsafe_b64decode(shown + "=")) == 65


@pytest.mark.parametrize(
    ("key", "contact", "named"),
    [
        ("not-a-key", "ana@example.com", "AIBERFINANCE_PUSH_PRIVATE_KEY"),
        (None, "", "AIBERFINANCE_PUSH_CONTACT"),
        (None, "mailto:ana@example.com", "AIBERFINANCE_PUSH_CONTACT"),
    ],
)
def test_the_service_does_not_start_on_settings_that_could_send_nothing(
    monkeypatch: pytest.MonkeyPatch, key: str | None, contact: str, named: str
) -> None:
    monkeypatch.setenv("AIBERFINANCE_CAPTURE_TOKEN", CAPTURE_TOKEN)
    monkeypatch.setenv("AIBERFINANCE_PUSH_PRIVATE_KEY", key or _new_key())
    monkeypatch.setenv("AIBERFINANCE_PUSH_CONTACT", contact)
    with pytest.raises(RuntimeError, match=named) as refused:
        app_from_env()
    assert "not-a-key" not in str(refused.value)
