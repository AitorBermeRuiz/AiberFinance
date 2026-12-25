"""The push sender, behind one port: it takes a reminder to one device."""

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class PushDevice:
    """A device registered for reminders, as its browser gave it. Whoever holds the
    endpoint and the keys can send to it, so they never go to the log nor to an answer."""

    endpoint: str = field(repr=False)
    p256dh: str = field(repr=False)
    auth: str = field(repr=False)


class DeviceExpired(Exception):
    """The browser no longer takes reminders at this endpoint, and never will."""


class PushFailed(Exception):
    """The reminder did not go out. Its text says why, without the endpoint."""


class PushSender(Protocol):
    @property
    def public_key(self) -> str:
        """The key a browser registers with, so that it takes reminders from this
        service only."""
        ...

    def send(self, device: PushDevice, count: int) -> None:
        """Raises DeviceExpired or PushFailed when it does not go out."""
        ...
