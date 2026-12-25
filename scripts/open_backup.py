"""The quarterly test of a backup, on the owner's computer: opens it with the private key
and prints last month's totals, to compare with the app's Summary (docs/backups.md).

    uv run --project service python scripts/open_backup.py BACKUP KEY_FILE

BACKUP is an aiberfinance-<UTC date and time>.db.age file and KEY_FILE the one age-keygen
wrote. The decrypted copy stays in memory: nothing is written to the disk. Last month is
the one before the backup was taken, so an old backup shows a month it holds whole.
"""

import argparse
import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pyrage import (  # type: ignore[import-untyped]
    DecryptError,
    IdentityError,
    decrypt,
    x25519,
)

from aiberfinance.capture.notice_reader import MADRID
from aiberfinance.movements.movements import euros
from aiberfinance.store import Store
from aiberfinance.store.decrypted import DecryptedBackup
from aiberfinance.store.snapshots import SnapshotFailed
from aiberfinance.totals.summary import income_by_category


class CannotOpen(Exception):
    """Why the backup cannot be read, in one sentence for the owner."""


def read_key(path: Path) -> x25519.Identity:
    """The private key of a file age-keygen wrote: one line, among comments."""
    # What the file holds stays out of every message: it is a secret.
    try:
        lines = path.read_text("utf-8").splitlines()
        [key] = [k for line in lines if (k := line.strip()) and k[0] != "#"]
        return x25519.Identity.from_str(key)
    except OSError as error:
        raise CannotOpen(f"{path} cannot be read: {error.strerror}") from None
    except (ValueError, IdentityError):
        raise CannotOpen(
            f"{path} does not hold one classic age private key (AGE-SECRET-KEY-1...)"
        ) from None


def open_backup(path: Path, key: x25519.Identity) -> Store:
    try:
        return DecryptedBackup(decrypt(path.read_bytes(), [key]))
    except OSError as error:
        raise CannotOpen(f"{path} cannot be read: {error.strerror}") from None
    except DecryptError:
        # age cannot always tell the two apart: a damaged header also matches no key.
        raise CannotOpen(
            f"{path.name} does not open with this key: "
            "it was encrypted for another one, or the file is damaged"
        ) from None
    except SnapshotFailed as error:
        raise CannotOpen(
            f"{path.name} opens with this key, but its store cannot be used: {error}"
        ) from None


def taken_at(backup: Path) -> datetime:
    """When the backup was taken, in Madrid: only its name says it."""
    written = re.search(r"\d{8}T\d{6}Z", backup.name)
    try:
        taken = datetime.strptime(written.group() if written else "", "%Y%m%dT%H%M%SZ")
    except ValueError:
        raise CannotOpen(
            f"the name {backup.name} does not say when it was taken: give it back "
            "its own, aiberfinance-<UTC date and time>.db.age"
        ) from None
    return taken.replace(tzinfo=UTC).astimezone(MADRID)


def totals(store: Store, month: str) -> str:
    """The month's expenses and income as the Summary counts them: by category, without
    the ones with nothing, and in total."""
    expenses, income = store.month_totals(month)
    spent = [(c["category"], c["spent_cents"]) for c in store.spent_by_category(month)]
    received = [(c.category, c.cents) for c in income_by_category(store, month)[0]]
    lines = []
    for title, categories, total in (
        ("Expenses", spent, expenses),
        ("Income", received, income),
    ):
        rows = [(name, cents) for name, cents in categories if cents]
        lines += ["", title]
        lines += [
            f"  {name:<30} {euros(cents):>14}"
            for name, cents in [*rows, ("Total", total)]
        ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Test a backup with the private key.")
    parser.add_argument("backup", type=Path, help="the .db.age file")
    parser.add_argument("key_file", type=Path, help="the file age-keygen wrote")
    arguments = parser.parse_args()
    try:
        store = open_backup(arguments.backup, read_key(arguments.key_file))
        taken = taken_at(arguments.backup)
    except CannotOpen as error:
        sys.exit(f"The backup was not opened: {error}")
    month = (taken.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    print(f"The key opens {arguments.backup.name}. Its totals of {month}:")
    print(totals(store, month))


if __name__ == "__main__":
    main()
