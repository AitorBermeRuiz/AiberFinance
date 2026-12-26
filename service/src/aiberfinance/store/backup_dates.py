"""When the backups were turned on, the last one confirmed outside the server and the
restore tests: what says whether one is due."""

from datetime import datetime, timedelta

from aiberfinance.store.base import StoreBase
from aiberfinance.store.changes import _log_change

_MOMENT = "%Y-%m-%d %H:%M"


class BackupDatesStore(StoreBase):
    def backup_dates(self, now: datetime) -> dict[str, datetime]:
        """The latest moment of each of 'backups_on', 'backup_confirmed' and
        'backup_tested' that has one, in now's zone. One over a day ahead was written by a
        wrong clock, since put right, and does not count: it would hide a card for years."""
        with self._connect() as connection:
            return {
                kind: datetime.strptime(latest, _MOMENT).replace(tzinfo=now.tzinfo)
                for kind, latest in connection.execute(
                    "SELECT kind, max(happened_at) FROM remembered WHERE kind IN "
                    "('backups_on', 'backup_confirmed', 'backup_tested') "
                    "AND happened_at <= ? GROUP BY kind",
                    ((now + timedelta(days=1)).strftime(_MOMENT),),
                )
            }

    def remember_backups_on(self, now: datetime) -> None:
        """Only the first time: what is due before any backup counts from here. One dated
        ahead of now, by a clock since put right, gives way."""
        with self._connect() as connection, connection:  # the second commits all
            connection.execute(
                "INSERT INTO remembered (kind, subject, happened_at) "
                "VALUES ('backups_on', '', :now) "
                "ON CONFLICT (kind, subject) DO UPDATE "
                "SET happened_at = excluded.happened_at WHERE happened_at > :now",
                {"now": now.strftime(_MOMENT)},
            )

    def remember_backup_confirmed(
        self, name: str, taken: datetime, now: datetime
    ) -> None:
        """Keeps the newest one confirmed, by when it was taken. One dated ahead of now,
        by a clock since put right, gives way to any other."""
        with self._connect() as connection, connection:  # the second commits all
            connection.execute(
                "INSERT INTO remembered (kind, subject, detail, happened_at) "
                "VALUES ('backup_confirmed', '', :name, :taken) "
                "ON CONFLICT (kind, subject) DO UPDATE "
                "SET detail = excluded.detail, happened_at = excluded.happened_at "
                "WHERE excluded.happened_at > happened_at OR happened_at > :now",
                {
                    "name": name,
                    "taken": taken.strftime(_MOMENT),
                    "now": now.strftime(_MOMENT),
                },
            )

    def mark_backup_tested(self, *, summary: str, changed_at: datetime) -> int | None:
        """Remember a restore test as one undoable change, its id; None when one is
        remembered at this very minute. Each test is a row, so undo brings back the one
        before."""
        with self._connect() as connection, connection:  # the second commits all
            connection.execute("BEGIN IMMEDIATE")
            moment = changed_at.strftime(_MOMENT)
            done = connection.execute(
                "INSERT OR IGNORE INTO remembered (kind, subject, happened_at) "
                "VALUES ('backup_tested', ?, ?)",
                (moment, moment),
            )
            if done.rowcount == 0:
                return None
            return _log_change(
                connection,
                "backup_tested",
                summary,
                {"remembered": [{"kind": "backup_tested", "subject": moment}]},
                changed_at,
            )
