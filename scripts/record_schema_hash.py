"""Records in store/base.py the SHA-256 of schema.sql followed by built_in.sql, the hash
`test_changing_the_schema_bumps_its_version.py` checks. `make schema-hash` runs it
after SCHEMA_VERSION is bumped; `make merge-main` after two branches changed the schema.
"""

import re
from hashlib import sha256
from pathlib import Path

PACKAGE = Path(__file__).parents[1] / "service" / "src" / "aiberfinance"
_HASH_LINE = re.compile(r'^SCHEMA_SHA256 = "[0-9a-f]*"$', re.MULTILINE)


def record(package: Path) -> str:
    """Writes the hash of the package's schema in its store/base.py, and returns it."""
    schema = (package / "schema.sql").read_bytes()
    digest = sha256(schema + (package / "built_in.sql").read_bytes()).hexdigest()
    base = package / "store" / "base.py"
    text, count = _HASH_LINE.subn(
        f'SCHEMA_SHA256 = "{digest}"', base.read_text("utf-8")
    )
    if count != 1:
        raise SystemExit(f"{base}: no single SCHEMA_SHA256 line to rewrite")
    base.write_text(text, "utf-8")
    return digest


if __name__ == "__main__":
    print(record(PACKAGE))
