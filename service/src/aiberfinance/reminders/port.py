"""The push sender, behind one port: it takes a reminder to one device."""

from dataclasses import dataclass, field
from typing import Any, ClassVar, Protocol

_HOUR = 60 * 60


@dataclass(frozen=True)
class PushDevice:
    """A device registered for reminders, as its browser gave it. Whoever holds the
    endpoint and the keys can send to it, so they never go to the log nor to an answer."""

    endpoint: str = field(repr=False)
    p256dh: str = field(repr=False)
    auth: str = field(repr=False)


@dataclass(frozen=True)
class InboxReminder:
    """How many things wait in the Inbox, and nothing else."""

    count: int
    # A newer one takes the place of one of the same topic still waiting for the device.
    topic: ClassVar[str] = "inbox"
    # How long a push service keeps it for a device that is off: until the next one is
    # near, which says the number of its own hour.
    kept_for_seconds: ClassVar[int] = 9 * _HOUR

    def content(self) -> dict[str, Any]:
        """What the device gets, as web/src/offline/reminders.ts reads it."""
        return {"count": self.count}


@dataclass(frozen=True)
class SurplusReminder:
    """What is left over in a month, and what that figure counted."""

    month: str  # 'YYYY-MM'
    surplus_cents: int
    expected_cents: int  # already taken off the surplus
    expected: tuple[str, ...]  # the names of the payments that sum it
    statements_missing: bool  # what only a statement brings may still change it
    topic: ClassVar[str] = "surplus"
    # It is sent once: it waits for a device that is off for a few days.
    kept_for_seconds: ClassVar[int] = 3 * 24 * _HOUR

    def content(self) -> dict[str, Any]:
        # The push services refuse a message over 4 KB: some names, cut, and how many more.
        named = [name[:40] for name in self.expected[:10]]
        return {
            "surplus": {
                "month": self.month,
                "surplus_cents": self.surplus_cents,
                "expected_cents": self.expected_cents,
                "expected": named,
                "expected_more": len(self.expected) - len(named),
                "statements_missing": self.statements_missing,
            }
        }


Reminder = InboxReminder | SurplusReminder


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

    def send(self, device: PushDevice, reminder: Reminder) -> None:
        """Raises DeviceExpired or PushFailed when it does not go out."""
        ...
