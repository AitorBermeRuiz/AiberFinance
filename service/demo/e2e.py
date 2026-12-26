"""The service for the end-to-end suite: every test on a fresh copy of the demo store, on
the suite's fixed day, so no test sees another's data and a run is the same on any day.

A test opens its run with PUT /e2e/runs/<run>, sends X-E2E-Run: <run> on every request,
and closes it with DELETE /e2e/runs/<run>. X-E2E-Backups-Since: <day> on the PUT says the
backups were turned on that day, and none was taken since. AIBERFINANCE_STORE is the demo store, generated
on the day of AIBERFINANCE_E2E_NOW, the instant every run's clock starts at.

uv run uvicorn --factory --app-dir demo e2e:app
"""

import itertools
import os
import shutil
import tempfile
import time
from contextlib import AsyncExitStack
from datetime import datetime, timedelta
from pathlib import Path

from anyio import to_thread
from fastapi import FastAPI
from serve import DemoAI
from starlette.types import Receive, Scope, Send

from aiberfinance.api import create_app
from aiberfinance.reminders.port import PushDevice, Reminder
from aiberfinance.shared.clock import MADRID
from aiberfinance.store import Store

PREFIX = "/e2e/runs/"


class DemoPush:
    """Turns the reminders on without a key nor a push service: its public key only has the
    shape of one, and nothing is sent."""

    public_key = "B" + "A" * 86

    def send(self, device: PushDevice, reminder: Reminder) -> None:
        pass


class Runs:
    def __init__(self, demo: Path, start: datetime, capture_token: str) -> None:
        self._demo = demo
        self._start = start
        self._token = capture_token
        self._folder = Path(tempfile.mkdtemp(prefix="aiberfinance-e2e-runs-"))
        self._runs: dict[str, tuple[FastAPI, AsyncExitStack]] = {}
        self._stores = itertools.count()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self._lifespan(receive, send)
        elif scope["type"] == "http" and scope["path"].startswith(PREFIX):
            await self._open_or_close(scope["path"][len(PREFIX) :], scope, send)
        else:
            run = dict(scope.get("headers", [])).get(b"x-e2e-run", b"").decode()
            if run not in self._runs:
                # 400, not 404: the suite's readiness check takes it as a service that answers.
                await _answer(send, 400, f"No end-to-end run named {run!r} is open.")
                return
            await self._runs[run][0](scope, receive, send)

    async def _open_or_close(self, run: str, scope: Scope, send: Send) -> None:
        if scope["method"] == "PUT" and run and run not in self._runs:
            store = self._folder / f"{next(self._stores)}.db"
            shutil.copy(self._demo, store)
            since = dict(scope["headers"]).get(b"x-e2e-backups-since")
            if since:
                day = datetime.fromisoformat(since.decode()).replace(tzinfo=MADRID)
                Store(store).remember_backups_on(day)
            opened = time.monotonic()
            app = create_app(
                store,
                capture_token=self._token,
                now=lambda: self._start + timedelta(seconds=time.monotonic() - opened),
                ai=DemoAI(),
                push=DemoPush(),
            )
            # The copy stays until the service stops: a request the closed page left in
            # flight still finds its store.
            stack = AsyncExitStack()
            await stack.enter_async_context(app.router.lifespan_context(app))
            self._runs[run] = (app, stack)
            await _answer(send, 204)
        elif scope["method"] == "DELETE" and run in self._runs:
            await self._runs.pop(run)[1].aclose()
            await _answer(send, 204)
        else:
            await _answer(send, 409, f"Cannot {scope['method']} the run {run!r}.")

    async def _lifespan(self, receive: Receive, send: Send) -> None:
        while True:
            message = await receive()
            if message["type"] == "lifespan.startup":
                # One request's work at a time across every run: the store's Python functions
                # inside SQLite fight for the GIL, so four year reads at once take 2.5 s each
                # instead of 0.2 s one after another, and a screen outlasts the test's wait.
                to_thread.current_default_thread_limiter().total_tokens = 1
                await send({"type": "lifespan.startup.complete"})
            elif message["type"] == "lifespan.shutdown":
                for _, stack in self._runs.values():
                    await stack.aclose()
                shutil.rmtree(self._folder)
                await send({"type": "lifespan.shutdown.complete"})
                return


async def _answer(send: Send, status: int, text: str = "") -> None:
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [(b"content-type", b"text/plain; charset=utf-8")],
        }
    )
    await send({"type": "http.response.body", "body": text.encode()})


def app() -> Runs:
    return Runs(
        Path(os.environ["AIBERFINANCE_STORE"]),
        datetime.fromisoformat(os.environ["AIBERFINANCE_E2E_NOW"]).astimezone(MADRID),
        os.environ["AIBERFINANCE_CAPTURE_TOKEN"],
    )
