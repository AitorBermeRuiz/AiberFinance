"""The thin HTTP layer: each operation hands over to the module of its area."""

import hmac
import os
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from aiberfinance.capture import CaptureAnswer, Notice, capture_notice
from aiberfinance.inbox import Inbox, read_inbox
from aiberfinance.notice_reader import MADRID
from aiberfinance.store import Store


def create_app(
    store_path: Path,
    *,
    capture_token: str,
    startup_data: Path | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(MADRID),
) -> FastAPI:
    """startup_data fills a new store; now is the clock, replaced by tests."""
    store = Store(store_path)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        store.open(startup_data)
        yield

    app = FastAPI(title="AiberFinance", lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(
        _: Request, error: RequestValidationError
    ) -> JSONResponse:
        # Names the fields only: echoing the input could leak a notice's card digits.
        fields = ", ".join(".".join(map(str, e["loc"])) for e in error.errors())
        return JSONResponse(
            status_code=422, content={"detail": f"Petición no válida en: {fields}."}
        )

    def require_capture_token(x_api_token: Annotated[str, Header()] = "") -> None:
        # Bytes: compare_digest refuses non-ASCII text. An empty token never matches.
        if not capture_token or not hmac.compare_digest(
            x_api_token.encode(), capture_token.encode()
        ):
            raise HTTPException(
                status_code=401,
                detail="Falta el token de captura o no es el correcto.",
            )

    # A dependency, so a caller without the token is refused before the body is read.
    @app.post("/api/capture/notices", dependencies=[Depends(require_capture_token)])
    def capture_notices(notice: Notice) -> CaptureAnswer:
        return capture_notice(store, notice, now())

    @app.get("/api/inbox")
    def get_inbox() -> Inbox:
        return read_inbox(store)

    return app


def app_from_env() -> FastAPI:
    """Entry point for `uvicorn --factory`. AIBERFINANCE_STORE is the store path,
    AIBERFINANCE_CAPTURE_TOKEN the capture token (required) and
    AIBERFINANCE_STARTUP_DATA the start-up data for a new store (optional)."""
    token = os.environ.get("AIBERFINANCE_CAPTURE_TOKEN", "")
    if not token:
        raise RuntimeError("AIBERFINANCE_CAPTURE_TOKEN is not set")
    startup = os.environ.get("AIBERFINANCE_STARTUP_DATA")
    return create_app(
        Path(os.environ.get("AIBERFINANCE_STORE", "aiberfinance.db")),
        capture_token=token,
        startup_data=Path(startup) if startup else None,
    )
