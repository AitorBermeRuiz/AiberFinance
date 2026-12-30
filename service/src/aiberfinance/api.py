"""The HTTP app: it opens the store, keeps the capture door shut without the token, gives
every refusal one shape and adds the routes of each area, which hand every operation
over to the area's own module."""

import hmac
import os
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from aiberfinance.accounts.routes import add_account_routes
from aiberfinance.ai.port import AI
from aiberfinance.ai.providers import ai_from_env
from aiberfinance.assets.routes import add_asset_routes
from aiberfinance.backups.backups import Backups, backups_from_env, nightly_backup
from aiberfinance.backups.routes import add_backup_routes
from aiberfinance.budget.routes import add_budget_routes
from aiberfinance.capture.routes import CAPTURE_DOOR, add_capture_routes
from aiberfinance.changes.routes import add_change_routes
from aiberfinance.deploy.routes import add_deploy_routes
from aiberfinance.inbox.routes import add_inbox_routes
from aiberfinance.movements.routes import add_movement_routes
from aiberfinance.recurring.routes import add_recurring_routes
from aiberfinance.refusals import REFUSALS
from aiberfinance.reminders.port import PushSender
from aiberfinance.reminders.reminders import reminder_jobs
from aiberfinance.reminders.routes import add_reminder_routes
from aiberfinance.reminders.web_push import web_push_from_env
from aiberfinance.rules.routes import add_rule_routes
from aiberfinance.shared.clock import MADRID
from aiberfinance.shared.scheduler import LOOK_EVERY_SECONDS, scheduled
from aiberfinance.statements.routes import add_statement_routes
from aiberfinance.store import Store
from aiberfinance.store.base import store_path_from_env
from aiberfinance.totals.routes import add_totals_routes

NO_TOKEN = "Falta el token de captura o no es el correcto."


class Refusal(BaseModel):
    detail: str  # why the request was refused: one Spanish sentence for the owner


def create_app(
    store_path: Path,
    *,
    capture_token: str,
    startup_data: Path | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(MADRID),
    ai: AI | None = None,
    owner_name: str = "",
    commit: str | None = None,
    backups: Backups | None = None,
    push: PushSender | None = None,
    look_every: float = LOOK_EVERY_SECONDS,
) -> FastAPI:
    """startup_data fills a new store; now is the clock, replaced by tests; ai is the
    external AI, none to propose without it; owner_name is the owner's, to tell the
    statement lines that name them; commit is the one the service was built from;
    backups takes one every night, none without it; push takes the reminders to the
    devices, none without it; look_every is how many seconds the
    scheduler waits between looks at the clock."""
    store = Store(store_path)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        store.open(startup_data)
        if backups:
            store.remember_backups_on(now())
        jobs = nightly_backup(backups, now) + reminder_jobs(store, push, now)
        async with scheduled(jobs, now, look_every):
            yield

    # Every refusal has one shape; FastAPI would document another for a 422.
    app = FastAPI(
        title="AiberFinance", lifespan=lifespan, responses={422: {"model": Refusal}}
    )

    @app.exception_handler(RequestValidationError)
    async def invalid_request(
        _: Request, error: RequestValidationError
    ) -> JSONResponse:
        # Names the fields only: echoing the input could leak a notice's card digits.
        fields = ", ".join(".".join(map(str, e["loc"])) for e in error.errors())
        return JSONResponse(
            status_code=422, content={"detail": f"Petición no válida en: {fields}."}
        )

    async def refuse(_: Request, error: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=REFUSALS[type(error)], content={"detail": str(error)}
        )

    for refusal in REFUSALS:
        app.add_exception_handler(refusal, refuse)

    def has_capture_token(x_api_token: str) -> bool:
        # Bytes: compare_digest refuses non-ASCII text. An empty token never matches.
        return bool(capture_token) and hmac.compare_digest(
            x_api_token.encode(), capture_token.encode()
        )

    # A middleware, because FastAPI parses a JSON body before it runs any dependency:
    # a caller without the token gets a 401 even for a body that is not JSON.
    @app.middleware("http")
    async def refuse_capture_without_token(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.url.path.startswith(CAPTURE_DOOR) and not has_capture_token(
            request.headers.get("x-api-token", "")
        ):
            return JSONResponse(status_code=401, content={"detail": NO_TOKEN})
        return await call_next(request)

    # Also a dependency, so the OpenAPI document names the header.
    def require_capture_token(x_api_token: Annotated[str, Header()] = "") -> None:
        if not has_capture_token(x_api_token):
            raise HTTPException(status_code=401, detail=NO_TOKEN)

    add_capture_routes(
        app, store, now, ai=ai, require_capture_token=require_capture_token
    )
    add_inbox_routes(app, store, now, ai=ai)
    add_movement_routes(app, store, now, ai=ai)
    add_change_routes(app, store, now, ai=ai)
    add_rule_routes(app, store, now, ai=ai)
    add_recurring_routes(app, store, now, ai=ai)
    add_statement_routes(app, store, now, ai=ai, owner_name=owner_name)
    add_account_routes(app, store, now)
    add_asset_routes(app, store, now)
    add_budget_routes(app, store, now)
    add_totals_routes(app, store, now)
    add_backup_routes(app, store, now, backups=backups)
    add_reminder_routes(app, store, now, push=push)
    add_deploy_routes(app, commit)

    return app


def app_from_env(*, ai: AI | None = None) -> FastAPI:
    """Entry point for `uvicorn --factory`. AIBERFINANCE_STORE is the store path,
    AIBERFINANCE_CAPTURE_TOKEN the capture token (required) and
    AIBERFINANCE_STARTUP_DATA the start-up data for a new store and AIBERFINANCE_OWNER_NAME
    the owner's name as their bank writes it (both optional). AIBERFINANCE_COMMIT is set
    by the image, from the commit it was built from. backups_from_env names the settings
    of the backups and web_push_from_env those of the reminders. ai is the
    external AI, for a factory that has one; else the configured one (ai_from_env)."""
    token = os.environ.get("AIBERFINANCE_CAPTURE_TOKEN", "")
    if not token:
        raise RuntimeError("AIBERFINANCE_CAPTURE_TOKEN is not set")
    startup = os.environ.get("AIBERFINANCE_STARTUP_DATA")
    if ai is None:
        ai = ai_from_env()
    store_path = store_path_from_env()
    return create_app(
        store_path,
        capture_token=token,
        startup_data=Path(startup) if startup else None,
        ai=ai,
        owner_name=os.environ.get("AIBERFINANCE_OWNER_NAME", ""),
        commit=os.environ.get("AIBERFINANCE_COMMIT") or None,
        backups=backups_from_env(Store(store_path)),
        push=web_push_from_env(),
    )
