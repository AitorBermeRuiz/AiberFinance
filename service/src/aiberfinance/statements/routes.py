"""The API's statements: uploading and listing them, joining and separating their lines,
and the reconciliation."""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import FastAPI, Query

from aiberfinance.ai.port import AI
from aiberfinance.changes.schemas import Change
from aiberfinance.shared.bounds import MONTH, Id
from aiberfinance.statements.approving_a_format import accept_format
from aiberfinance.statements.reconciliation import read_reconciliation
from aiberfinance.statements.schemas import (
    ChosenAccount,
    JoinByHand,
    LineKind,
    Reconciliation,
    Separated,
    Statements,
    StatementUpload,
    UploadAnswer,
    UploadUnderWay,
)
from aiberfinance.statements.statement_formats import StatementPreviews
from aiberfinance.statements.statement_lines import mark_line
from aiberfinance.statements.statements import (
    join_by_hand,
    read_statements,
    separate,
    upload_statements,
)
from aiberfinance.store import Store


def add_statement_routes(
    app: FastAPI,
    store: Store,
    now: Callable[[], datetime],
    *,
    ai: AI | None,
    owner_name: str,
) -> None:
    previews = StatementPreviews()
    # shortcut: one for the whole service, so two devices uploading at once see the steps
    # of the last to start; give each upload an id if that ever happens.
    under_way = UploadUnderWay(files=[])

    @app.post("/api/movements/{movement_id}/join")
    def join(movement_id: Id, choice: JoinByHand) -> Change:
        """Join the movement with a statement line by hand."""
        return join_by_hand(store, movement_id, choice, now(), ai)

    @app.post("/api/movements/{movement_id}/unjoin")
    def unjoin(movement_id: Id) -> Separated:
        """Separate the movement from the statement line joined to it."""
        return separate(store, movement_id, now(), ai, owner_name)

    @app.post("/api/statements")
    def upload(files: StatementUpload) -> UploadAnswer:
        """Each file's content in base64; each is answered on its own, in order."""
        return upload_statements(
            store, files, now(), ai, previews, owner_name, under_way
        )

    @app.get("/api/statements/under-way")
    async def get_upload_under_way() -> UploadUnderWay:
        """How far the upload or the approval under way has got, file by file. async: it
        only reads memory, and waits for no thread behind the upload itself."""
        return under_way

    @app.post("/api/statements/previews/{preview_id}/accept")
    def accept_preview(preview_id: Id, chosen: ChosenAccount) -> UploadAnswer:
        """Save the template the AI proposed for a file, and upload it to the account
        chosen: the one suggested, created now, or an existing one."""
        return accept_format(
            store, previews, preview_id, chosen, now(), ai, owner_name, under_way
        )

    @app.put("/api/statement-lines/{line_id}/kind")
    def mark_statement_line(line_id: Id, marked: LineKind) -> Change:
        """Mark a line as the credit card's settlement or the virtual card's top-up:
        the movement it created goes."""
        return mark_line(store, line_id, marked, now(), ai)

    @app.get("/api/statements")
    def get_statements() -> Statements:
        return read_statements(store)

    @app.get("/api/reconciliation")
    def get_reconciliation(
        month: Annotated[str | None, Query(pattern=MONTH)] = None,
    ) -> Reconciliation:
        """month defaults to last month on the service's clock: the one to square."""
        last_month = (now().replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
        return read_reconciliation(store, month or last_month)
