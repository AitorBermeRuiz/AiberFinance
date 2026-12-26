"""The backups (glossary: copia): the store's file, verified and encrypted with a public
key whose private half never touches the server, in a folder that keeps the last ones."""

import hashlib
import logging
import os
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from datetime import time as hour
from pathlib import Path

from pyrage import RecipientError, encrypt, x25519  # type: ignore[import-untyped]

from aiberfinance.shared.scheduler import DailyJob
from aiberfinance.store import Store

KEPT = 7
NIGHTLY_AT = hour(3)
_SUFFIX = ".db.age"
_NAME = f"aiberfinance-%Y%m%dT%H%M%SZ{_SUFFIX}"
_log = logging.getLogger(__name__)


class Backups:
    def __init__(self, store: Store, folder: Path, public_key: str) -> None:
        """public_key is a classic age recipient ('age1...', X25519): pyrage does not
        take the post-quantum ones age-keygen makes by default."""
        self._store = store
        self._folder = folder
        try:
            self._recipient = x25519.Recipient.from_str(public_key)
        except RecipientError:
            # Without the value: the private key may have been put there by mistake.
            raise RuntimeError(
                "AIBERFINANCE_BACKUP_PUBLIC_KEY is not a classic age public key "
                "(age1..., 62 characters): make one with age-keygen -pq=false"
            ) from None

    def take(self, now: datetime) -> Path:
        """A new backup in the folder, and out go the oldest over the last KEPT. When
        no backup can be taken it raises, and the folder stays as it was."""
        encrypted = encrypt(self._store.snapshot(), [self._recipient])
        self._folder.mkdir(parents=True, exist_ok=True)
        name = _name(now)
        backup = self._folder / name
        # Written under another name, so whoever reads the folder never finds half of one.
        partial = self._folder / f".{name}.{os.getpid()}.partial"
        try:
            with partial.open("wb") as file:
                file.write(encrypted)
                file.flush()
                os.fsync(file.fileno())
            partial.replace(backup)
        finally:
            partial.unlink(missing_ok=True)
        try:
            self._tidy(backup, now)
        except OSError as error:
            # The new backup is there all the same.
            _log.warning("The old backups could not be deleted: %s", error)
        return backup

    def take_nightly(self, now: datetime) -> Path:
        try:
            return self.take(now)
        finally:
            # Again each night, taken or not: a clock that was ahead at the first start and
            # was put right since left a date that says nothing.
            self._store.remember_backups_on(now)

    def with_digest(self, sha256: str, now: datetime) -> tuple[Path, datetime] | None:
        """The backup in the folder whose file has this digest, and when its name says it
        was taken, in now's zone."""
        for backup in self._folder.glob(f"aiberfinance-*{_SUFFIX}"):
            try:
                taken = datetime.strptime(backup.name, _NAME).replace(tzinfo=UTC)
                with backup.open("rb") as file:
                    digest = hashlib.file_digest(file, "sha256").hexdigest()
            except (ValueError, FileNotFoundError):
                continue  # not a backup, or one just deleted to make room
            except OSError as error:
                # It must not stop the good ones from being confirmed.
                _log.warning("%s could not be read: %s", backup.name, error)
                continue
            if digest == sha256:
                return backup, taken.astimezone(now.tzinfo)
        return None

    def _tidy(self, newest: Path, now: datetime) -> None:
        """Out go the oldest backups over the last KEPT, and what a service killed while
        it wrote one left half done: another may be writing its own now."""
        # One dated over a day ahead comes from a wrong clock: it counts as the oldest, or
        # it would keep its place for years and push the new ones out.
        tomorrow = _name(now + timedelta(days=1))
        by_age = sorted(
            self._folder.glob(f"aiberfinance-*{_SUFFIX}"),
            key=lambda backup: (
                backup == newest,
                backup.name <= tomorrow,
                backup.name,
            ),
        )
        for old in by_age[:-KEPT]:
            old.unlink(missing_ok=True)
        an_hour_ago = time.time() - 3600
        for partial in self._folder.glob(".aiberfinance-*.partial"):
            if partial.stat().st_mtime < an_hour_ago:
                partial.unlink(missing_ok=True)


def _name(taken: datetime) -> str:
    """In UTC, so that the names sort by age also when the clocks go back."""
    return taken.astimezone(UTC).strftime(_NAME)


def backups_from_env(store: Store) -> Backups | None:
    """The backups AIBERFINANCE_BACKUP_PUBLIC_KEY turns on, in the folder
    AIBERFINANCE_BACKUP_FOLDER ('backups' unless given); None without a key."""
    public_key = os.environ.get("AIBERFINANCE_BACKUP_PUBLIC_KEY", "").strip()
    if not public_key:
        return None
    folder = os.environ.get("AIBERFINANCE_BACKUP_FOLDER") or "backups"
    return Backups(store, Path(folder), public_key)


def nightly_backup(
    backups: Backups | None, now: Callable[[], datetime]
) -> list[DailyJob]:
    """What the scheduler runs each night: nothing, and a warning, with backups off."""
    if backups is None:
        _log.warning("Backups are off: AIBERFINANCE_BACKUP_PUBLIC_KEY is not set")
        return []
    return [DailyJob("nightly backup", NIGHTLY_AT, lambda: backups.take_nightly(now()))]
