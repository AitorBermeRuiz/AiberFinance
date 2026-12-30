"""The API's changes: the recent ones, and undoing one."""

from collections.abc import Callable
from datetime import datetime

from fastapi import FastAPI

from aiberfinance.ai.port import AI
from aiberfinance.changes.changes import read_recent_changes, undo_change
from aiberfinance.changes.schemas import Change, RecentChanges
from aiberfinance.shared.bounds import Id
from aiberfinance.store import Store


def add_change_routes(
    app: FastAPI, store: Store, now: Callable[[], datetime], *, ai: AI | None
) -> None:
    @app.get("/api/changes")
    def get_changes() -> RecentChanges:
        return read_recent_changes(store)

    @app.post("/api/changes/{change_id}/undo")
    def undo(change_id: Id) -> Change:
        return undo_change(store, change_id, now(), ai)
