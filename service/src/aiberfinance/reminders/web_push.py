"""The push sender over Web Push: each reminder goes, encrypted for its device, through the
push service of the device's browser (Apple's, Google's, Mozilla's or Microsoft's)."""

import base64
import json
import os

import requests
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from py_vapid import Vapid02  # type: ignore[import-untyped]
from pywebpush import WebPushException, webpush  # type: ignore[import-untyped]

from aiberfinance.reminders.port import DeviceExpired, PushDevice, PushFailed

# How long a push service keeps a reminder for a device that is off: until the next one is
# near, which says the number of its own hour.
KEPT_FOR_SECONDS = 9 * 60 * 60
TIMEOUT_SECONDS = 10
_GONE = (404, 410)


class WebPush:
    def __init__(self, private_key: str, contact: str) -> None:
        """private_key is the VAPID one, in base64url; contact, the email address the push
        services ask a sender for."""
        try:
            self._key = Vapid02.from_string(private_key)
        except Exception:
            # Without the value: it is a secret.
            raise RuntimeError(
                "AIBERFINANCE_PUSH_PRIVATE_KEY is not a Web Push private key: "
                "make one with python -m aiberfinance.reminders"
            ) from None
        self._contact = f"mailto:{contact}"

    @property
    def public_key(self) -> str:
        point: bytes = self._key.public_key.public_bytes(
            Encoding.X962, PublicFormat.UncompressedPoint
        )
        return base64.urlsafe_b64encode(point).rstrip(b"=").decode()

    def send(self, device: PushDevice, count: int) -> None:
        try:
            with requests.Session() as session:
                session.max_redirects = 0  # a push service answers by itself
                webpush(
                    {
                        "endpoint": device.endpoint,
                        "keys": {"p256dh": device.p256dh, "auth": device.auth},
                    },
                    data=json.dumps({"count": count}),
                    vapid_private_key=self._key,
                    vapid_claims={"sub": self._contact},
                    timeout=TIMEOUT_SECONDS,
                    ttl=KEPT_FOR_SECONDS,
                    # A newer one takes the place of one still waiting for the device.
                    headers={"Topic": "inbox"},
                    requests_session=session,
                )
        except Exception as error:
            # Only its kind: the text of any of them may hold the endpoint.
            why = type(error).__name__
            if isinstance(error, WebPushException) and error.response is not None:
                if error.response.status_code in _GONE:
                    raise DeviceExpired from None
                why = f"the push service answered {error.response.status_code}"
            raise PushFailed(why) from None


def web_push_from_env() -> WebPush | None:
    """The sender AIBERFINANCE_PUSH_PRIVATE_KEY turns on, with the contact in
    AIBERFINANCE_PUSH_CONTACT; None without a key."""
    private_key = os.environ.get("AIBERFINANCE_PUSH_PRIVATE_KEY", "").strip()
    if not private_key:
        return None
    contact = os.environ.get("AIBERFINANCE_PUSH_CONTACT", "").strip()
    if "@" not in contact or ":" in contact:
        raise RuntimeError(
            "AIBERFINANCE_PUSH_CONTACT is not an email address: the push services ask "
            "for one with AIBERFINANCE_PUSH_PRIVATE_KEY"
        )
    return WebPush(private_key, contact)
