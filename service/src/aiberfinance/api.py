"""The thin HTTP layer: each operation hands over to the module of its area."""

import hmac
import os
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, StringConstraints

from aiberfinance.accounts import (
    AccountPatch,
    Accounts,
    AccountToAdd,
    CardPatch,
    NewCard,
    add_account,
    add_card,
    change_account,
    change_card,
    read_accounts,
)
from aiberfinance.advance_notices import (
    AdvanceNoticeAnswer,
    accept_advance_notice,
    ignore_advance_notice,
)
from aiberfinance.ai import AI
from aiberfinance.ai_providers import ai_from_env
from aiberfinance.approving_a_format import (
    ChosenAccount,
    accept_format,
)
from aiberfinance.asset_month import AssetMonth, read_asset_month
from aiberfinance.asset_year import AssetYear, read_asset_year
from aiberfinance.assets import Asset, Assets, NewAsset, add_asset, read_assets
from aiberfinance.bounds import Id
from aiberfinance.budget import Budget, Categories, read_budget, read_categories
from aiberfinance.budget_year import BudgetYear, read_budget_year
from aiberfinance.capture import (
    CaptureAnswer,
    Cash,
    Notice,
    RecentNotices,
    capture_cash,
    capture_notice,
)
from aiberfinance.categories import (
    CategoryPatch,
    NewCap,
    NewCategory,
    Retirement,
    add_category,
    change_category,
    retire_category,
    set_cap,
)
from aiberfinance.changes import (
    Change,
    RecentChanges,
    read_recent_changes,
    undo_change,
)
from aiberfinance.inbox import (
    AccountChoice,
    ExpectedRefund,
    Inbox,
    PaymentSplit,
    SplitChoice,
    TransferChoice,
    choose_split,
    confirm_movement,
    expect_refund,
    move_to_account,
    propose_split,
    read_inbox,
    turn_into_transfer,
)
from aiberfinance.movements import (
    HandEntry,
    Movement,
    MovementDetail,
    delete_movement,
    enter_movement,
    find_movements,
    read_movement_detail,
)
from aiberfinance.notice_reader import MADRID
from aiberfinance.reconciliation import Reconciliation, read_reconciliation
from aiberfinance.recurring import (
    Marked,
    NewRecurring,
    Recurring,
    RecurringPatch,
    Stop,
    add_recurring,
    change_recurring,
    mark_recurring,
    read_recurring,
    stop_recurring,
)
from aiberfinance.refusals import REFUSALS
from aiberfinance.repeat_suggestions import (
    RepeatDismissal,
    dismiss_repeat_suggestion,
)
from aiberfinance.rules import (
    NewRule,
    RuleChange,
    RulePatch,
    Rules,
    RuleSuggestion,
    change_rule,
    create_rule,
    delete_rule,
    read_rules,
    suggest_rule,
)
from aiberfinance.same_as import (
    SameAsAnswer,
    not_same,
    same_as,
)
from aiberfinance.statement_formats import StatementPreviews
from aiberfinance.statement_lines import LineKind, mark_line
from aiberfinance.statements import (
    JoinByHand,
    Separated,
    Statements,
    StatementUpload,
    UploadAnswer,
    join_by_hand,
    read_statements,
    separate,
    upload_statements,
)
from aiberfinance.store import Store
from aiberfinance.summary import Summary, read_summary

# The public door: everything under it requires the token header, so a new capture
# operation is closed until it is given the token too.
CAPTURE_DOOR = "/api/capture/"
MONTH = r"^\d{4}-(0[1-9]|1[0-2])$"  # 'YYYY-MM'
DATED_MONTH = r"^[1-9]\d{3}-(0[1-9]|1[0-2])$"  # a MONTH with days: year 0 has none
# '<expense id>:<cents>', both within the bounds of an Id and of PositiveCents.
TYPED = r"^\d{1,18}:\d{1,12}$"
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
) -> FastAPI:
    """startup_data fills a new store; now is the clock, replaced by tests; ai is the
    external AI, none to propose without it; owner_name is the owner's, to tell the
    statement lines that name them."""
    store = Store(store_path)
    recent_notices = RecentNotices()
    previews = StatementPreviews()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        store.open(startup_data)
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

    @app.post(f"{CAPTURE_DOOR}notices", dependencies=[Depends(require_capture_token)])
    def capture_notices(notice: Notice) -> CaptureAnswer:
        return capture_notice(store, notice, now(), recent_notices, ai)

    @app.post(f"{CAPTURE_DOOR}cash", dependencies=[Depends(require_capture_token)])
    def capture_cash_expense(cash: Cash) -> CaptureAnswer:
        return capture_cash(store, cash, now(), ai)

    @app.get("/api/inbox")
    def get_inbox() -> Inbox:
        return read_inbox(store, now().strftime("%Y-%m"))

    @app.get("/api/movements")
    def get_movements(
        month: Annotated[str | None, Query(pattern=MONTH)] = None,
        account: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
        category: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
        status: Literal["pending", "confirmed"] | None = None,
        text: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
    ) -> list[Movement]:
        """Newest first; every filter given narrows the list, none lists all. text
        searches the merchant, contact, memo and display name."""
        return find_movements(
            store,
            month=month,
            account=account,
            category=category,
            status=status,
            text=text,
        )

    @app.get("/api/movements/{movement_id}")
    def get_movement(movement_id: Id) -> MovementDetail:
        return read_movement_detail(store, movement_id)

    @app.post("/api/movements")
    def enter(entry: HandEntry) -> Movement:
        return enter_movement(store, entry, now(), ai)

    @app.delete("/api/movements/{movement_id}")
    def delete(movement_id: Id) -> Change:
        return delete_movement(store, movement_id, now(), ai)

    @app.get("/api/movements/{movement_id}/rule-suggestion")
    def get_rule_suggestion(
        movement_id: Id,
        category: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
    ) -> RuleSuggestion:
        """category defaults to the expense's own."""
        return suggest_rule(store, movement_id, category)

    @app.get("/api/movements/{movement_id}/refund-candidates")
    def get_refund_candidates(
        movement_id: Id,
        q: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
        ticked: Annotated[list[Id] | None, Query()] = None,
        typed: Annotated[
            list[Annotated[str, StringConstraints(pattern=TYPED)]] | None, Query()
        ] = None,
    ) -> PaymentSplit:
        """q searches every expense by merchant or memo; ticked are the expenses to
        split the payment among; typed, '<expense id>:<cents>', what the owner typed
        for one."""
        return propose_split(store, movement_id, q, ticked or [], typed or [])

    @app.post("/api/movements/{movement_id}/confirm")
    def confirm(movement_id: Id) -> Change:
        return confirm_movement(store, movement_id, now(), ai)

    @app.post("/api/movements/{movement_id}/same-as")
    def join_same_as(movement_id: Id, answer: SameAsAnswer) -> Change:
        """movement_id is the notice's."""
        return same_as(store, movement_id, answer, now())

    @app.post("/api/advance-notices/{notice_id}/accept")
    def accept_notice(notice_id: Id, answer: AdvanceNoticeAnswer) -> RuleChange:
        """It repeats: add the recurring payment the notice announces."""
        return accept_advance_notice(store, notice_id, answer, now(), ai)

    @app.post("/api/advance-notices/{notice_id}/ignore")
    def ignore_notice(notice_id: Id) -> Change:
        return ignore_advance_notice(store, notice_id, now())

    @app.post("/api/repeat-suggestions/dismiss")
    def dismiss_suggestion(dismissal: RepeatDismissal) -> Change:
        """«No»: the merchant does not repeat; its card never comes back."""
        return dismiss_repeat_suggestion(store, dismissal, now())

    @app.post("/api/movements/{movement_id}/not-same")
    def keep_both(movement_id: Id, answer: SameAsAnswer) -> Change:
        """movement_id is the notice's."""
        return not_same(store, movement_id, answer, now())

    @app.put("/api/movements/{movement_id}/splits")
    def choose(movement_id: Id, choice: SplitChoice) -> Change:
        return choose_split(store, movement_id, choice, now(), ai)

    @app.put("/api/movements/{movement_id}/transfer")
    def make_transfer(movement_id: Id, choice: TransferChoice) -> Change:
        return turn_into_transfer(store, movement_id, choice, now(), ai)

    @app.put("/api/movements/{movement_id}/account")
    def move(movement_id: Id, choice: AccountChoice) -> Change:
        """Move a movement to the account it belongs to."""
        return move_to_account(store, movement_id, choice, now())

    @app.put("/api/movements/{movement_id}/expected-refund")
    def expect(movement_id: Id, expected: ExpectedRefund) -> Change:
        return expect_refund(store, movement_id, expected, now())

    @app.post("/api/movements/{movement_id}/join")
    def join(movement_id: Id, choice: JoinByHand) -> Change:
        """Join the movement with a statement line by hand."""
        return join_by_hand(store, movement_id, choice, now(), ai)

    @app.post("/api/movements/{movement_id}/unjoin")
    def unjoin(movement_id: Id) -> Separated:
        """Separate the movement from the statement line joined to it."""
        return separate(store, movement_id, now(), ai, owner_name)

    @app.post("/api/movements/{movement_id}/recurring")
    def mark_as_recurring(movement_id: Id, marked: Marked) -> RuleChange:
        """Make the expense a recurring payment: its rule gains the frequency."""
        return mark_recurring(store, movement_id, marked, now(), ai)

    @app.get("/api/changes")
    def get_changes() -> RecentChanges:
        return read_recent_changes(store)

    @app.post("/api/changes/{change_id}/undo")
    def undo(change_id: Id) -> Change:
        return undo_change(store, change_id, now())

    @app.get("/api/rules")
    def get_rules() -> Rules:
        return read_rules(store)

    @app.post("/api/rules")
    def add_rule(new: NewRule) -> RuleChange:
        return create_rule(store, new, now(), ai)

    @app.patch("/api/rules/{rule_id}")
    def edit_rule(rule_id: Id, patch: RulePatch) -> RuleChange:
        return change_rule(store, rule_id, patch, now(), ai)

    @app.delete("/api/rules/{rule_id}")
    def remove_rule(rule_id: Id) -> Change:
        return delete_rule(store, rule_id, now())

    @app.get("/api/recurring")
    def get_recurring(
        month: Annotated[str | None, Query(pattern=DATED_MONTH)] = None,
    ) -> Recurring:
        """month defaults to this month on the service's clock."""
        return read_recurring(store, month or now().strftime("%Y-%m"))

    @app.post("/api/recurring")
    def add_recurring_payment(new: NewRecurring) -> RuleChange:
        return add_recurring(store, new, now(), ai)

    @app.patch("/api/recurring/{rule_id}")
    def edit_recurring_payment(rule_id: Id, patch: RecurringPatch) -> RuleChange:
        return change_recurring(store, rule_id, patch, now(), ai)

    @app.post("/api/recurring/{rule_id}/stop")
    def stop_recurring_payment(rule_id: Id, stop: Stop) -> Change:
        """«Ya no lo pago»: not expected from stop.month on."""
        return stop_recurring(store, rule_id, stop, now())

    @app.post("/api/statements")
    def upload(files: StatementUpload) -> UploadAnswer:
        """Each file's content in base64; each is answered on its own, in order."""
        return upload_statements(store, files, now(), ai, previews, owner_name)

    @app.post("/api/statements/previews/{preview_id}/accept")
    def accept_preview(preview_id: Id, chosen: ChosenAccount) -> UploadAnswer:
        """Save the template the AI proposed for a file, and upload it to the account
        chosen: the one suggested, created now, or an existing one."""
        return accept_format(store, previews, preview_id, chosen, now(), ai, owner_name)

    @app.put("/api/statement-lines/{line_id}/kind")
    def mark_statement_line(line_id: Id, marked: LineKind) -> Change:
        """Mark a line as the credit card's settlement or the virtual card's top-up:
        the movement it created goes."""
        return mark_line(store, line_id, marked, now(), ai)

    @app.get("/api/statements")
    def get_statements() -> Statements:
        return read_statements(store)

    @app.get("/api/accounts")
    def get_accounts() -> Accounts:
        return read_accounts(store)

    @app.post("/api/accounts")
    def post_account(new: AccountToAdd) -> Change:
        return add_account(store, new, now())

    @app.patch("/api/accounts/{account_id}")
    def patch_account(account_id: Id, patch: AccountPatch) -> Change:
        return change_account(store, account_id, patch, now())

    @app.post("/api/cards")
    def post_card(new: NewCard) -> Change:
        return add_card(store, new, now())

    @app.patch("/api/cards/{card_id}")
    def patch_card(card_id: Id, patch: CardPatch) -> Change:
        return change_card(store, card_id, patch, now())

    @app.get("/api/assets")
    def get_assets() -> Assets:
        return read_assets(store)

    @app.post("/api/assets")
    def post_asset(new: NewAsset) -> Asset:
        return add_asset(store, new)

    @app.get("/api/assets/{asset_id}/month")
    def get_asset_month(
        asset_id: Id, month: Annotated[str | None, Query(pattern=DATED_MONTH)] = None
    ) -> AssetMonth:
        """month defaults to this month on the service's clock."""
        return read_asset_month(
            store, asset_id, month or now().strftime("%Y-%m"), now().date()
        )

    @app.get("/api/assets/{asset_id}/year")
    def get_asset_year(
        asset_id: Id, year: Annotated[int | None, Query(ge=1000, le=9999)] = None
    ) -> AssetYear:
        """year defaults to this year on the service's clock."""
        return read_asset_year(store, asset_id, year or now().year, now().date())

    @app.get("/api/categories")
    def get_categories() -> Categories:
        return read_categories(store, now().strftime("%Y-%m"))

    @app.post("/api/categories")
    def new_category(new: NewCategory) -> Change:
        return add_category(store, new, now())

    @app.patch("/api/categories/{category_id}")
    def edit_category(category_id: Id, patch: CategoryPatch) -> Change:
        return change_category(store, category_id, patch, now())

    @app.put("/api/categories/{category_id}/cap")
    def cap_category(category_id: Id, cap: NewCap) -> Change:
        """Valid from that month until changed; setting it again replaces it."""
        return set_cap(store, category_id, cap, now())

    @app.post("/api/categories/{category_id}/retire")
    def retire(category_id: Id, retirement: Retirement) -> Change:
        """Merge the category into another of the same kind and retire it."""
        return retire_category(store, category_id, retirement, now())

    @app.get("/api/budget")
    def get_budget(
        month: Annotated[str | None, Query(pattern=MONTH)] = None,
    ) -> Budget:
        """month defaults to this month on the service's clock."""
        return read_budget(store, month or now().strftime("%Y-%m"))

    @app.get("/api/budget/year")
    def get_budget_year(
        year: Annotated[int | None, Query(ge=1000, le=9999)] = None,
    ) -> BudgetYear:
        """year defaults to this year on the service's clock."""
        moment = now()
        return read_budget_year(store, year or moment.year, moment.date())

    @app.get("/api/summary")
    def get_summary(
        month: Annotated[str | None, Query(pattern=DATED_MONTH)] = None,
    ) -> Summary:
        """month defaults to this month on the service's clock."""
        return read_summary(store, month or now().strftime("%Y-%m"), now().date())

    @app.get("/api/reconciliation")
    def get_reconciliation(
        month: Annotated[str | None, Query(pattern=MONTH)] = None,
    ) -> Reconciliation:
        """month defaults to last month on the service's clock: the one to square."""
        last_month = (now().replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
        return read_reconciliation(store, month or last_month)

    return app


def app_from_env(*, ai: AI | None = None) -> FastAPI:
    """Entry point for `uvicorn --factory`. AIBERFINANCE_STORE is the store path,
    AIBERFINANCE_CAPTURE_TOKEN the capture token (required) and
    AIBERFINANCE_STARTUP_DATA the start-up data for a new store and AIBERFINANCE_OWNER_NAME
    the owner's name as their bank writes it (both optional). ai is the
    external AI, for a factory that has one; else the configured one (ai_from_env)."""
    token = os.environ.get("AIBERFINANCE_CAPTURE_TOKEN", "")
    if not token:
        raise RuntimeError("AIBERFINANCE_CAPTURE_TOKEN is not set")
    startup = os.environ.get("AIBERFINANCE_STARTUP_DATA")
    if ai is None:
        ai = ai_from_env()
    return create_app(
        Path(os.environ.get("AIBERFINANCE_STORE", "aiberfinance.db")),
        capture_token=token,
        startup_data=Path(startup) if startup else None,
        ai=ai,
        owner_name=os.environ.get("AIBERFINANCE_OWNER_NAME", ""),
    )
