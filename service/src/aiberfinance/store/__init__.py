"""The store: one SQLite file. This package is the only code that touches it, one module
per area; Store gathers them behind one object."""

from aiberfinance.store.accounts import AccountsStore
from aiberfinance.store.advance_notices import AdvanceNoticesStore
from aiberfinance.store.assets import AssetsStore
from aiberfinance.store.backup_dates import BackupDatesStore
from aiberfinance.store.budget import BudgetStore
from aiberfinance.store.built_in_rules import BuiltInRulesStore
from aiberfinance.store.categories import CategoriesStore
from aiberfinance.store.category_room import CategoryRoomStore
from aiberfinance.store.corrections import CorrectionsStore
from aiberfinance.store.joining import JoiningStore
from aiberfinance.store.movement_reading import MovementReadingStore
from aiberfinance.store.movements import MovementsStore
from aiberfinance.store.own_transfers import OwnTransfersStore
from aiberfinance.store.pay_back import PayBackStore
from aiberfinance.store.push_devices import PushDevicesStore
from aiberfinance.store.reconciliation import ReconciliationStore
from aiberfinance.store.recurring import RecurringStore
from aiberfinance.store.removals import RemovalsStore
from aiberfinance.store.rules import RulesStore
from aiberfinance.store.same_as import SameAsStore
from aiberfinance.store.searches import SearchesStore
from aiberfinance.store.separating import SeparatingStore
from aiberfinance.store.snapshots import SnapshotsStore
from aiberfinance.store.statement_formats import StatementFormatsStore
from aiberfinance.store.statements import StatementsStore
from aiberfinance.store.surplus_reminders import SurplusRemindersStore
from aiberfinance.store.transfers import TransfersStore
from aiberfinance.store.undoing import UndoStore


class Store(
    AccountsStore,
    AdvanceNoticesStore,
    AssetsStore,
    BackupDatesStore,
    BudgetStore,
    BuiltInRulesStore,
    CategoriesStore,
    CategoryRoomStore,
    CorrectionsStore,
    JoiningStore,
    MovementReadingStore,
    MovementsStore,
    OwnTransfersStore,
    PayBackStore,
    PushDevicesStore,
    ReconciliationStore,
    RecurringStore,
    RemovalsStore,
    RulesStore,
    SameAsStore,
    SearchesStore,
    SeparatingStore,
    SnapshotsStore,
    StatementFormatsStore,
    StatementsStore,
    SurplusRemindersStore,
    TransfersStore,
    UndoStore,
):
    pass
