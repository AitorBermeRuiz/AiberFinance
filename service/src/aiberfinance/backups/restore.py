"""Puts a decrypted backup, read from the standard input, in the place of the store. The
service must be stopped: docs/backups.md has the steps around this one.

python -m aiberfinance.backups.restore < restored.db
"""

import sys
from datetime import datetime

from aiberfinance.shared.clock import MADRID
from aiberfinance.store.base import store_path_from_env
from aiberfinance.store.replacing import replace_store


def main() -> None:
    store = store_path_from_env()
    try:
        kept = replace_store(sys.stdin.buffer.read(), store, datetime.now(MADRID))
    except Exception as error:
        sys.exit(f"The backup was not restored: {error}")
    print(f"The backup is now the store at {store}.")
    if kept:
        print(f"The store it replaced is in {kept}.")


if __name__ == "__main__":
    main()
