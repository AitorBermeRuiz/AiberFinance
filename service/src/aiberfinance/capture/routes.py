"""The API's capture: the two capture operations behind the token, the hand entry a notice
may be, and advance notices."""

from collections.abc import Callable
from datetime import datetime

from fastapi import Depends, FastAPI

from aiberfinance.ai.port import AI
from aiberfinance.capture.advance_notices import (
    accept_advance_notice,
    ignore_advance_notice,
)
from aiberfinance.capture.capture import RecentNotices, capture_cash, capture_notice
from aiberfinance.capture.same_as import not_same, same_as
from aiberfinance.capture.schemas import (
    AdvanceNoticeAnswer,
    CaptureAnswer,
    Cash,
    Notice,
    SameAsAnswer,
)
from aiberfinance.changes.schemas import Change
from aiberfinance.rules.schemas import RuleChange
from aiberfinance.shared.bounds import Id
from aiberfinance.store import Store

# The public door: everything under it requires the token header, so a new capture
# operation is closed until it is given the token too.
CAPTURE_DOOR = "/api/capture/"


def add_capture_routes(
    app: FastAPI,
    store: Store,
    now: Callable[[], datetime],
    *,
    ai: AI | None,
    require_capture_token: Callable[..., None],
) -> None:
    recent_notices = RecentNotices()

    @app.post(f"{CAPTURE_DOOR}notices", dependencies=[Depends(require_capture_token)])
    def capture_notices(notice: Notice) -> CaptureAnswer:
        return capture_notice(store, notice, now(), recent_notices, ai)

    @app.post(f"{CAPTURE_DOOR}cash", dependencies=[Depends(require_capture_token)])
    def capture_cash_expense(cash: Cash) -> CaptureAnswer:
        return capture_cash(store, cash, now(), ai)

    @app.post("/api/movements/{movement_id}/same-as")
    def join_same_as(movement_id: Id, answer: SameAsAnswer) -> Change:
        """movement_id is the notice's."""
        return same_as(store, movement_id, answer, now(), ai)

    @app.post("/api/advance-notices/{notice_id}/accept")
    def accept_notice(notice_id: Id, answer: AdvanceNoticeAnswer) -> RuleChange:
        """It repeats: add the recurring payment the notice announces."""
        return accept_advance_notice(store, notice_id, answer, now(), ai)

    @app.post("/api/advance-notices/{notice_id}/ignore")
    def ignore_notice(notice_id: Id) -> Change:
        return ignore_advance_notice(store, notice_id, now())

    @app.post("/api/movements/{movement_id}/not-same")
    def keep_both(movement_id: Id, answer: SameAsAnswer) -> Change:
        """movement_id is the notice's."""
        return not_same(store, movement_id, answer, now())
