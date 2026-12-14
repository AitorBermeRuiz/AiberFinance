"""The store: one SQLite file. This package is the only code that touches it, one module
per area; Store gathers them behind one object."""

from aiberfinance.store.accounts import AccountsStore
from aiberfinance.store.assets import AssetsStore
from aiberfinance.store.budget import BudgetStore
from aiberfinance.store.changes import ChangesStore
from aiberfinance.store.movements import MovementsStore
from aiberfinance.store.pay_back import PayBackStore
from aiberfinance.store.refund_rules import RefundRulesStore
from aiberfinance.store.rules import RulesStore


class Store(
    AccountsStore,
    AssetsStore,
    BudgetStore,
    ChangesStore,
    MovementsStore,
    PayBackStore,
    RefundRulesStore,
    RulesStore,
):
    pass
