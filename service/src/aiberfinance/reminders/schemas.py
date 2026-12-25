"""The reminders area's request and response models: what its endpoints take and give."""

from typing import Annotated
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

# The browsers' push services: Chrome's, Safari's, Firefox's and Edge's. The service sends
# to no other place, whatever address it is asked to register.
PUSH_SERVICES = (
    "googleapis.com",
    "google.com",
    "push.apple.com",
    "push.services.mozilla.com",
    "notify.windows.com",
)


def _of_a_push_service(endpoint: str) -> str:
    url = urlsplit(endpoint)
    known = any(url.netloc.endswith(f".{service}") for service in PUSH_SERVICES)
    if url.scheme != "https" or not known:
        raise ValueError("not the address of a browser's push service")
    return endpoint


class DeviceToRegister(BaseModel):
    """What the browser gives of its push subscription."""

    model_config = ConfigDict(extra="forbid")

    endpoint: Annotated[
        str,
        Field(max_length=2000, pattern=r"^https://[A-Za-z0-9.-]+/[!-~]*$"),
        AfterValidator(_of_a_push_service),
    ]
    p256dh: str = Field(pattern=r"^[A-Za-z0-9_-]{87}$")  # base64url of 65 bytes
    auth: str = Field(pattern=r"^[A-Za-z0-9_-]{22}$")  # base64url of 16 bytes


class Reminders(BaseModel):
    # What a browser registers with; None when the service has no key for reminders.
    public_key: str | None
    # The SHA-256 of each registered endpoint, in hexadecimal: enough for a device to find
    # itself, and nothing to send to it with.
    devices: list[str]
