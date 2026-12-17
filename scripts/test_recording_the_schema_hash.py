"""`make schema-hash`: records the hash the schema test expects, so nobody runs shasum by
hand nor merges two branches' hashes."""

from hashlib import sha256
from pathlib import Path

from record_schema_hash import record


def test_the_hash_of_schema_and_built_in_rows_is_written_in_base(
    tmp_path: Path,
) -> None:
    (tmp_path / "store").mkdir()
    (tmp_path / "schema.sql").write_text("CREATE TABLE a (id INTEGER);\n", "utf-8")
    (tmp_path / "built_in.sql").write_text("INSERT INTO a VALUES (1);\n", "utf-8")
    base = tmp_path / "store" / "base.py"
    base.write_text('SCHEMA_VERSION = 4\nSCHEMA_SHA256 = "0123abc"\nx = 1\n', "utf-8")

    record(tmp_path)

    expected = sha256(
        b"CREATE TABLE a (id INTEGER);\nINSERT INTO a VALUES (1);\n"
    ).hexdigest()
    assert base.read_text("utf-8") == (
        f'SCHEMA_VERSION = 4\nSCHEMA_SHA256 = "{expected}"\nx = 1\n'
    )
