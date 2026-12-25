"""The surplus reminders already sent, each with its figure."""

from datetime import datetime

from aiberfinance.store.base import StoreBase


class SurplusRemindersStore(StoreBase):
    def surplus_reminders(self) -> dict[str, int]:
        """The surplus each month's reminder said, by month ('YYYY-MM'), oldest first."""
        with self._connect() as connection:
            return {
                month: int(cents)
                for month, cents in connection.execute(
                    "SELECT subject, detail FROM remembered "
                    "WHERE kind = 'surplus_notified' ORDER BY subject"
                )
            }

    def remember_surplus_reminder(self, month: str, cents: int, now: datetime) -> bool:
        """Whether it was not remembered yet: only then may it be sent."""
        with self._connect() as connection, connection:  # the second commits all
            done = connection.execute(
                "INSERT OR IGNORE INTO remembered (kind, subject, detail, happened_at) "
                "VALUES ('surplus_notified', ?, ?, ?)",
                (month, str(cents), now.strftime("%Y-%m-%d %H:%M")),
            )
            return done.rowcount == 1

    def forget_surplus_reminder(self, month: str) -> None:
        with self._connect() as connection, connection:  # the second commits all
            connection.execute(
                "DELETE FROM remembered WHERE kind = 'surplus_notified' AND subject = ?",
                (month,),
            )
