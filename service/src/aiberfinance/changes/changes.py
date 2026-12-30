"""Changes: what the owner did recently, and undoing any of it."""

from datetime import datetime
from functools import partial

from aiberfinance.ai.port import AI
from aiberfinance.changes.schemas import Change, LoggedChange, RecentChanges
from aiberfinance.movements.movements import on_settle
from aiberfinance.store import Store


class NoSuchChange(Exception):
    pass


class CannotUndo(Exception):
    pass


RECENT_LIMIT = 50  # enough to find a wrong tap; older changes stay in the log


def read_recent_changes(store: Store) -> RecentChanges:
    return RecentChanges(
        changes=[
            LoggedChange.model_validate(c) for c in store.recent_changes(RECENT_LIMIT)
        ]
    )


def undo_change(store: Store, change_id: int, now: datetime, ai: AI | None) -> Change:
    change = store.change(change_id)
    if change is None:
        raise NoSuchChange("Ese cambio no existe.")
    summary = f"Deshecho: {change['summary']}"
    outcome = store.undo(
        change_id,
        summary=summary,
        changed_at=now,
        settle=partial(on_settle(ai), only_proposed=True),
    )
    if outcome == "already_undone":
        raise CannotUndo("Ese cambio ya está deshecho.")
    if outcome == "changed_after":
        raise CannotUndo(
            "No se puede deshacer: el movimiento ha cambiado después de ese cambio."
        )
    if outcome == "rule_changed_after":
        raise CannotUndo(
            "No se puede deshacer: la regla ha cambiado después de ese cambio."
        )
    if outcome == "lines_used_after":
        raise CannotUndo(
            "No se puede deshacer: un cambio posterior usa líneas de ese extracto."
        )
    if outcome == "refunded_after":
        raise CannotUndo(
            "No se puede deshacer: un pago posterior es el reembolso de un movimiento "
            "de ese cambio."
        )
    if outcome == "category_changed_after":
        raise CannotUndo(
            "No se puede deshacer: la categoría ha cambiado después de ese cambio."
        )
    if outcome == "rules_collide":
        raise CannotUndo("No se puede deshacer: ya hay otra regla igual.")
    if outcome == "refund_gone":
        raise CannotUndo(
            "No se puede deshacer: el gasto de ese reembolso ya no existe o ya no "
            "tiene sitio para él."
        )
    if outcome == "category_below_zero":
        raise CannotUndo(
            "No se puede deshacer: una categoría quedaría por debajo de cero, por los "
            "reembolsos que ya tiene ese mes."
        )
    if outcome == "figures_changed_after":
        raise CannotUndo(
            "No se puede deshacer: la cuenta, la tarjeta o el piso ha cambiado después "
            "de ese cambio."
        )
    if outcome == "used_after":
        raise CannotUndo(
            "No se puede deshacer: ya hay movimientos o extractos en esa cuenta o "
            "tarjeta."
        )
    if outcome == "account_name_taken":
        raise CannotUndo("No se puede deshacer: ya hay otra cuenta con ese nombre.")
    if outcome == "account_bank_taken":
        raise CannotUndo("No se puede deshacer: ya hay otra cuenta de ese banco.")
    if outcome == "account_kind_taken":
        raise CannotUndo(
            "No se puede deshacer: dejaría dos cuentas de efectivo o de inversiones, "
            "o un banco en una cuenta que no es de banco."
        )
    if outcome == "is_an_undo":
        raise CannotUndo(
            "Un «Deshecho» no se puede deshacer: vuelve a hacer el cambio."
        )
    return Change(change_id=outcome, summary=summary)
