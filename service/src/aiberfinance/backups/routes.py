"""The API's backups: the workflow engine confirms one, and the owner marks the restore
test done."""

from collections.abc import Callable
from datetime import datetime

from fastapi import FastAPI

from aiberfinance.backups.backups import Backups
from aiberfinance.backups.reminders import confirm_backup, mark_backup_tested
from aiberfinance.backups.schemas import ConfirmedBackup, UploadedBackup
from aiberfinance.changes.schemas import Change
from aiberfinance.store import Store


def add_backup_routes(
    app: FastAPI, store: Store, now: Callable[[], datetime], *, backups: Backups | None
) -> None:
    @app.post("/api/backups/confirm")
    def confirm(uploaded: UploadedBackup) -> ConfirmedBackup:
        """The backup with this digest is safe outside the server. Called by the workflow
        engine over the container network: docs/workflows-contract.md."""
        return confirm_backup(store, backups, uploaded.sha256, now())

    @app.post("/api/backups/tested")
    def mark_tested() -> Change:
        """The restore test the Inbox asks for is done."""
        return mark_backup_tested(store, now())
