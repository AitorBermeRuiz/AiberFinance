"""The reminders (glossary: recordatorio): at their hours, every registered device is told
how many things wait in the Inbox, and nothing else."""

import hashlib
import logging
from collections.abc import Callable
from datetime import datetime, time

from aiberfinance.inbox.inbox import read_inbox
from aiberfinance.reminders.port import (
    DeviceExpired,
    PushDevice,
    PushFailed,
    PushSender,
)
from aiberfinance.reminders.schemas import DeviceToRegister, Reminders
from aiberfinance.shared.scheduler import DailyJob
from aiberfinance.store import Store

REMINDED_AT = (time(8), time(18))
_log = logging.getLogger(__name__)


class RemindersOff(Exception):
    pass


def read_reminders(store: Store, push: PushSender | None) -> Reminders:
    return Reminders(
        public_key=push.public_key if push else None,
        devices=[_id(device["endpoint"]) for device in store.push_devices()],
    )


def register_device(
    store: Store, push: PushSender | None, device: DeviceToRegister, now: datetime
) -> Reminders:
    if push is None:
        raise RemindersOff("Los recordatorios están apagados: falta su clave.")
    store.register_push_device(
        device.endpoint, p256dh=device.p256dh, auth=device.auth, registered_at=now
    )
    return read_reminders(store, push)


def unregister_device(store: Store, push: PushSender | None, device: str) -> Reminders:
    """Also when it is not registered, as after the service removed it for expired."""
    for registered in store.push_devices():
        if _id(registered["endpoint"]) == device:
            store.remove_push_device(registered["endpoint"])
    return read_reminders(store, push)


def reminder_jobs(
    store: Store, push: PushSender | None, now: Callable[[], datetime]
) -> list[DailyJob]:
    """What the scheduler runs at each hour: nothing, and a warning, without a sender."""
    if push is None:
        _log.warning("Reminders are off: AIBERFINANCE_PUSH_PRIVATE_KEY is not set")
        return []
    return [
        DailyJob(f"{at:%H:%M} reminder", at, lambda: _remind(store, push, now()))
        for at in REMINDED_AT
    ]


def _remind(store: Store, push: PushSender, now: datetime) -> None:
    count = read_inbox(store, now).count
    if count == 0:
        return
    for device in store.push_devices():
        # A device that fails takes the reminder from no other.
        try:
            push.send(PushDevice(**device), count)
        except DeviceExpired:
            store.remove_push_device(device["endpoint"])
            _log.info("A device that expired was removed")
        except PushFailed as error:
            _log.warning("A reminder did not go out: %s", error)


def _id(endpoint: str) -> str:
    return hashlib.sha256(endpoint.encode()).hexdigest()
