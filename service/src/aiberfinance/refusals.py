"""What each area refuses, by the HTTP status that answers it."""

from aiberfinance.accounts.accounts import (
    CannotSave,
    InvalidCard,
    NoSuchAccount,
    NoSuchCard,
)
from aiberfinance.assets.asset_figures import InvalidFigure
from aiberfinance.assets.asset_month import NoSuchAsset
from aiberfinance.assets.assets import CannotAddAsset
from aiberfinance.backups.reminders import NoSuchBackup, NoTestDue
from aiberfinance.budget.categories import (
    CannotChangeCategory,
    CategoryRetired,
    InvalidCategory,
    NoSuchCategory,
)
from aiberfinance.capture.advance_notices import (
    NoAdvanceNoticeQuestion,
    NoSuchAdvanceNotice,
)
from aiberfinance.capture.same_as import CannotJoin, NoQuestion
from aiberfinance.changes.changes import CannotUndo, NoSuchChange
from aiberfinance.inbox.inbox import CannotChoose, InvalidChoice, NotPending
from aiberfinance.movements.movements import CannotDelete, InvalidEntry, NoSuchMovement
from aiberfinance.recurring.repeat_suggestions import NoRepeatSuggestion
from aiberfinance.reminders.reminders import RemindersOff
from aiberfinance.rules.rules import InvalidRule, NoRuleFor, NoSuchRule, RuleCollides
from aiberfinance.statements.approving_a_format import CannotApprove, NoSuchPreview
from aiberfinance.statements.statement_lines import CannotMark, NoSuchLine
from aiberfinance.statements.statements import NotJoined

# Each area's refusals, by the status that answers them; the sentence is the refusal's own.
REFUSALS: dict[type[Exception], int] = {
    NoSuchMovement: 404,
    NoSuchAsset: 404,
    NoSuchAdvanceNotice: 404,
    NoAdvanceNoticeQuestion: 409,
    NoRepeatSuggestion: 409,
    NoSuchBackup: 409,
    NoTestDue: 409,
    RemindersOff: 409,
    NoSuchChange: 404,
    NoSuchCategory: 404,
    NoSuchRule: 404,
    NoSuchAccount: 404,
    NoSuchCard: 404,
    CannotSave: 409,
    InvalidCard: 422,
    NoSuchPreview: 404,
    NoSuchLine: 404,
    CannotMark: 409,
    CannotApprove: 409,
    NotPending: 409,
    NoQuestion: 409,
    CannotJoin: 409,
    NotJoined: 409,
    CannotChoose: 409,
    CannotChangeCategory: 409,
    CategoryRetired: 409,
    CannotUndo: 409,
    CannotDelete: 409,
    RuleCollides: 409,
    NoRuleFor: 409,
    InvalidChoice: 422,
    InvalidEntry: 422,
    InvalidRule: 422,
    InvalidCategory: 422,
    CannotAddAsset: 409,
    InvalidFigure: 422,
}
