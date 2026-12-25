"""What keeps the backups from silently rotting: the workflow engine confirms each one it
took outside, and the Inbox says when that stops («Copia sin hacer») and when it is time
to test one («Toca probar una copia»)."""

from calendar import monthrange
from datetime import date, datetime, timedelta

from aiberfinance.backups.backups import Backups
from aiberfinance.backups.schemas import BackupReminder, ConfirmedBackup
from aiberfinance.changes.schemas import Change
from aiberfinance.store import Store

CONFIRMED_EVERY = timedelta(days=2)
TESTED_EVERY_MONTHS = 3


class NoSuchBackup(Exception):
    pass


class NoTestDue(Exception):
    pass


def confirm_backup(
    store: Store, backups: Backups | None, sha256: str, now: datetime
) -> ConfirmedBackup:
    if backups is None:
        raise NoSuchBackup("Las copias están apagadas: falta la clave pública.")
    found = backups.with_digest(sha256, now)
    if found is None:
        raise NoSuchBackup("Ninguna copia de la carpeta tiene esa huella.")
    backup, taken = found
    if taken > now + timedelta(days=1):
        # A wrong clock took it, so it cannot say how old it is.
        raise NoSuchBackup("Esa copia tiene una fecha futura: no se puede confirmar.")
    # When it was taken, not when it was confirmed: an old one confirmed night after night
    # would hide that there are no new ones.
    store.remember_backup_confirmed(backup.name, min(taken, now), now)
    return ConfirmedBackup(backup=backup.name)


def backup_not_done(store: Store, now: datetime) -> BackupReminder | None:
    """Two days without a confirmed backup. Also when the backups are now off, if they
    were ever on: the service may have lost its key."""
    dates = store.backup_dates(now)
    confirmed = dates.get("backup_confirmed")
    since = confirmed or dates.get("backups_on")
    if since is None or now < since + CONFIRMED_EVERY:
        return None
    return BackupReminder(last=confirmed.date().isoformat() if confirmed else None)


def backup_test_due(store: Store, now: datetime) -> BackupReminder | None:
    """Three months since the last restore test, or since the backups were turned on."""
    dates = store.backup_dates(now)
    tested = dates.get("backup_tested")
    since = tested or dates.get("backups_on")
    if since is None or now.date() < _months_after(since.date(), TESTED_EVERY_MONTHS):
        return None
    return BackupReminder(last=tested.date().isoformat() if tested else None)


def mark_backup_tested(store: Store, now: datetime) -> Change:
    summary = "Probada una copia."
    change_id = (
        store.mark_backup_tested(summary=summary, changed_at=now)
        if backup_test_due(store, now)
        else None
    )
    if change_id is None:
        raise NoTestDue("Todavía no toca probar una copia.")
    return Change(change_id=change_id, summary=summary)


def _months_after(day: date, months: int) -> date:
    """The same day of a later month, or its last one when it is shorter."""
    years, month = divmod(day.month - 1 + months, 12)
    year, month = day.year + years, month + 1
    return date(year, month, min(day.day, monthrange(year, month)[1]))
