"""The API's reminders: each device registers and unregisters itself."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import FastAPI, Path

from aiberfinance.reminders.port import PushSender
from aiberfinance.reminders.reminders import (
    read_reminders,
    register_device,
    unregister_device,
)
from aiberfinance.reminders.schemas import DeviceToRegister, Reminders
from aiberfinance.store import Store

DeviceId = Annotated[str, Path(pattern=r"^[0-9a-f]{64}$")]


def add_reminder_routes(
    app: FastAPI, store: Store, now: Callable[[], datetime], *, push: PushSender | None
) -> None:
    @app.get("/api/reminders")
    def get_reminders() -> Reminders:
        """Whether there are reminders, and which devices get them."""
        return read_reminders(store, push)

    @app.post("/api/reminders/devices")
    def register(device: DeviceToRegister) -> Reminders:
        """This device gets the reminders from now on. Registered again, it is one."""
        return register_device(store, push, device, now())

    @app.delete("/api/reminders/devices/{device}")
    def unregister(device: DeviceId) -> Reminders:
        """This device, as the list of devices names it, gets no more reminders."""
        return unregister_device(store, push, device)
