"""The thin HTTP layer: each operation hands over to the module of its area."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from aiberfinance.inbox import Inbox, read_inbox
from aiberfinance.store import Store


def create_app(store_path: Path) -> FastAPI:
    store = Store(store_path)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        store.open()
        yield

    app = FastAPI(title="AiberFinance", lifespan=lifespan)

    @app.get("/api/inbox")
    def get_inbox() -> Inbox:
        return read_inbox(store)

    return app


def app_from_env() -> FastAPI:
    """Entry point for `uvicorn --factory`; the store path is AIBERFINANCE_STORE."""
    return create_app(Path(os.environ.get("AIBERFINANCE_STORE", "aiberfinance.db")))
