"""The devices registered for reminders, as their browsers gave them."""

from datetime import datetime

from aiberfinance.store.base import StoreBase


class PushDevicesStore(StoreBase):
    def push_devices(self) -> list[dict[str, str]]:
        """Each one's endpoint, p256dh and auth, the oldest first."""
        with self._connect() as connection:
            return [
                {"endpoint": endpoint, "p256dh": p256dh, "auth": auth}
                for endpoint, p256dh, auth in connection.execute(
                    "SELECT endpoint, p256dh, auth FROM push_device ORDER BY id"
                )
            ]

    def register_push_device(
        self, endpoint: str, *, p256dh: str, auth: str, registered_at: datetime
    ) -> None:
        """One already registered takes the new keys."""
        with self._connect() as connection, connection:  # the second commits all
            connection.execute(
                "INSERT INTO push_device (endpoint, p256dh, auth, registered_at) "
                "VALUES (?, ?, ?, ?) ON CONFLICT (endpoint) DO UPDATE SET "
                "p256dh = excluded.p256dh, auth = excluded.auth, "
                "registered_at = excluded.registered_at",
                (endpoint, p256dh, auth, registered_at.strftime("%Y-%m-%d %H:%M")),
            )

    def remove_push_device(self, endpoint: str) -> None:
        with self._connect() as connection, connection:  # the second commits all
            connection.execute(
                "DELETE FROM push_device WHERE endpoint = ?", (endpoint,)
            )
