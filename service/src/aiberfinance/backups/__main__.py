"""Takes a backup now, the same as the nightly one: before a schema change, or before
loading the history. It reads the service's own settings, and the service may be running.

python -m aiberfinance.backups
"""

import sys
from datetime import datetime

from aiberfinance.backups.backups import backups_from_env
from aiberfinance.capture.notice_reader import MADRID
from aiberfinance.store import Store
from aiberfinance.store.base import store_path_from_env


def main() -> None:
    try:
        backups = backups_from_env(Store(store_path_from_env()))
        if backups is None:
            raise RuntimeError("AIBERFINANCE_BACKUP_PUBLIC_KEY is not set")
        print(backups.take(datetime.now(MADRID)))
    except Exception as error:
        sys.exit(f"No backup was taken: {error}")


if __name__ == "__main__":
    main()
