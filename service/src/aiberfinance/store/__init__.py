"""The store: one SQLite file. This package is the only code that touches it, one module
per area; Store gathers them behind one object."""

from aiberfinance.store.accounts import AccountsStore
from aiberfinance.store.budget import BudgetStore
from aiberfinance.store.changes import ChangesStore
from aiberfinance.store.movements import MovementsStore


class Store(AccountsStore, BudgetStore, ChangesStore, MovementsStore):
    pass
