"""The quarterly test of a backup: a made-up store and a throwaway key pair, through the
command the owner runs."""

import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pyrage import encrypt, x25519  # type: ignore[import-untyped]

from aiberfinance.api import create_app
from aiberfinance.backups.backups import Backups
from aiberfinance.capture.notice_reader import MADRID
from aiberfinance.movements.movements import euros
from aiberfinance.store import Store

REPO = Path(__file__).parents[1]
KEY = x25519.Identity.generate()
# What the "+" screen sends, in cents. Only November's may count.
MOVEMENTS = (
    ("2026-10-30", -9999, "Alimentación"),
    ("2026-11-03", -1240, "Alimentación"),
    ("2026-11-04", -120000, "Hogar"),
    ("2026-11-05", -4127, "Piso"),  # the flat's: taken off the income
    ("2026-11-27", 150000, "Nómina"),
    ("2026-12-01", -8888, "Alimentación"),
)


@pytest.fixture
def store_path(tmp_path: Path) -> Path:
    return tmp_path / "store.db"


@pytest.fixture
def api(store_path: Path) -> TestClient:
    """The service on a made-up store with a few movements."""
    api = TestClient(
        create_app(
            store_path,
            capture_token="made-up",
            startup_data=REPO / "service" / "demo" / "startup.sql",
            now=lambda: datetime(2026, 12, 1, 0, 15, tzinfo=MADRID),
        )
    )
    with api:
        for day, cents, category in MOVEMENTS:
            answer = api.post(
                "/api/movements",
                json={
                    "account": "Efectivo",
                    "date": day,
                    "amount_cents": cents,
                    "category": category,
                    "memo": "Ejemplo",
                },
            )
            assert answer.status_code == 200, answer.text
    return api


@pytest.fixture
def mac(tmp_path: Path) -> Path:
    """The folder of the owner's computer with the key, as age-keygen writes it."""
    folder = tmp_path / "mac"
    folder.mkdir()
    (folder / "backup.key").write_text(
        f"# created: 2026-11-01T10:00:00+01:00\n# public key: {KEY.to_public()}\n{KEY}\n",
        "utf-8",
    )
    return folder


@pytest.fixture
def backup(api: TestClient, store_path: Path, mac: Path) -> Path:
    # 00:30 on the 1st in Madrid is still the day before in UTC, which the name writes.
    taken = datetime(2026, 12, 1, 0, 30, tzinfo=MADRID)
    return Backups(Store(store_path), mac, str(KEY.to_public())).take(taken)


def open_backup(
    mac: Path, backup: Path, key: str = "backup.key"
) -> "subprocess.CompletedProcess[str]":
    """Runs the command there, and holds it to leaving the folder as it was."""
    before = {p: p.read_bytes() for p in mac.rglob("*")}
    done = subprocess.run(
        [sys.executable, REPO / "scripts/open_backup.py", backup, mac / key],
        cwd=mac,
        env=os.environ | {"TMPDIR": str(mac), "HOME": str(mac)},
        capture_output=True,
        encoding="utf-8",
    )
    assert {p: p.read_bytes() for p in mac.rglob("*")} == before
    return done


def refusal(done: "subprocess.CompletedProcess[str]") -> str:
    assert (done.returncode, done.stdout) == (1, "")
    [sentence] = done.stderr.splitlines()
    assert sentence.startswith("The backup was not opened: ")
    assert str(KEY) not in sentence
    return sentence


def rows(printed: str) -> list[list[str]]:
    """The printed lines, each as its name and its amount."""
    return [line.strip().split("  ", 1) for line in printed.splitlines()]


def test_the_totals_of_last_month_are_the_ones_the_summary_shows(
    api: TestClient, mac: Path, backup: Path
) -> None:
    done = open_backup(mac, backup)

    assert (done.returncode, done.stderr) == (0, "")
    assert "2026-11" in done.stdout.splitlines()[0]
    with api:
        summary = api.get("/api/summary", params={"month": "2026-11"}).json()
    month = summary["year"][10]
    assert (month["expenses_cents"], month["income_cents"]) == (121240, 145873)
    expected = [
        *((c["category"], c["spent_cents"]) for c in summary["categories"]),
        ("Total", month["expenses_cents"]),
        *((c["category"], c["cents"]) for c in summary["income_by_category"]),
        ("Total", month["income_cents"]),
    ]
    amounts = [(r[0], r[1].strip()) for r in rows(done.stdout) if len(r) == 2]
    assert amounts == [(name, euros(cents)) for name, cents in expected if cents]


def test_another_key_or_a_damaged_file_ends_with_one_sentence(
    mac: Path, backup: Path
) -> None:
    (mac / "other.key").write_text(f"{x25519.Identity.generate()}\n", "utf-8")
    whole = backup.read_bytes()
    cut, changed = mac / "cut.db.age", mac / "changed.db.age"
    cut.write_bytes(whole[:-1000])
    changed.write_bytes(whole[:5000] + bytes([whole[5000] ^ 1]) + whole[5001:])

    for done in (
        open_backup(mac, backup, "other.key"),
        open_backup(mac, cut),
        open_backup(mac, changed),
    ):
        assert "encrypted for another one, or the file is damaged" in refusal(done)


def test_a_key_file_without_a_key_it_can_use_is_said_without_showing_it(
    mac: Path, backup: Path
) -> None:
    (mac / "public.key").write_text(f"{KEY.to_public()}\n", "utf-8")
    (mac / "post-quantum.key").write_text("AGE-SECRET-KEY-PQ-1EXAMPLE\n", "utf-8")
    (mac / "empty.key").touch()
    (mac / "binary.key").write_bytes(b"\xff\xfe\x00")

    for name in ("public.key", "post-quantum.key", "empty.key", "binary.key"):
        said = refusal(open_backup(mac, backup, name))
        assert "does not hold one classic age private key" in said
        assert "EXAMPLE" not in said
    assert "cannot be read" in refusal(open_backup(mac, backup, "missing.key"))
    assert "cannot be read" in refusal(open_backup(mac, mac / "missing.db.age"))


def test_what_opens_but_is_not_a_store_it_can_read_is_said(
    store_path: Path, mac: Path, backup: Path
) -> None:
    with closing(sqlite3.connect(store_path)) as store, store:
        store.execute("PRAGMA user_version = 1")
    contents = {
        "schema version 1": store_path.read_bytes(),
        "SQLite cannot read it": b"not a store" * 1000,
    }
    for reason, content in contents.items():
        other = mac / "other.db.age"
        other.write_bytes(encrypt(content, [KEY.to_public()]))
        assert reason in refusal(open_backup(mac, other))


def test_a_backup_whose_name_does_not_say_when_it_was_taken_is_refused(
    mac: Path, backup: Path
) -> None:
    for name in ("renamed.db.age", "aiberfinance-20261399T020000Z.db.age"):
        renamed = mac / name
        renamed.write_bytes(backup.read_bytes())
        assert "does not say when it was taken" in refusal(open_backup(mac, renamed))
