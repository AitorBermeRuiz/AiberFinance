"""The reminders (glossary: recordatorio): at their hours, every registered device is told
how many things wait in the Inbox and, on the last day of the month, what is left over."""

import hashlib
import logging
from collections.abc import Callable
from datetime import datetime, time, timedelta

from aiberfinance.budget.budget import expected_payments, read_budget
from aiberfinance.inbox.inbox import read_inbox
from aiberfinance.reminders.port import (
    DeviceExpired,
    InboxReminder,
    PushDevice,
    PushFailed,
    PushSender,
    Reminder,
    SurplusReminder,
)
from aiberfinance.reminders.schemas import DeviceToRegister, Reminders
from aiberfinance.shared.scheduler import DailyJob
from aiberfinance.statements.reconciliation import statements_missing
from aiberfinance.store import Store

REMINDED_AT = (time(8), time(18))
SURPLUS_REMINDED_AT = time(18)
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
    ] + [
        DailyJob(
            f"{SURPLUS_REMINDED_AT:%H:%M} surplus reminder",
            SURPLUS_REMINDED_AT,
            lambda: _remind_of_surplus(store, push, now()),
        )
    ]


def _remind(store: Store, push: PushSender, now: datetime) -> None:
    count = read_inbox(store, now).count
    if count > 0:
        _send(store, push, InboxReminder(count))


def _remind_of_surplus(store: Store, push: PushSender, now: datetime) -> None:
    """On the last day of the month, once, and only when something is left over."""
    if (now + timedelta(days=1)).day != 1 or not store.push_devices():
        return
    # The scheduler runs a missed hour as soon as it can: of the day before, it is early.
    if now.time() < SURPLUS_REMINDED_AT:
        return
    month = now.strftime("%Y-%m")
    personal = read_budget(store, month).personal
    if personal.surplus_cents is None:
        return
    reminder = SurplusReminder(
        month=month,
        surplus_cents=personal.surplus_cents,
        expected_cents=personal.expected_cents,
        expected=tuple(p.display_name for p in expected_payments(store, month)),
        statements_missing=statements_missing(store, now.date()),
    )
    # Remembered before it goes out: a service that stops half way never sends it twice.
    if not store.remember_surplus_reminder(month, reminder.surplus_cents, now):
        return
    if not _send(store, push, reminder):
        store.forget_surplus_reminder(month)  # nobody was told a figure


def _send(store: Store, push: PushSender, reminder: Reminder) -> bool:
    """To every device; whether it went out to any."""
    went_out = False
    for device in store.push_devices():
        # A device that fails takes the reminder from no other.
        try:
            push.send(PushDevice(**device), reminder)
            went_out = True
        except DeviceExpired:
            store.remove_push_device(device["endpoint"])
            _log.info("A device that expired was removed")
        except PushFailed as error:
            _log.warning("A reminder did not go out: %s", error)
    return went_out


def _id(endpoint: str) -> str:
    return hashlib.sha256(endpoint.encode()).hexdigest()
