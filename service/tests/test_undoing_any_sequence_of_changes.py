"""Any sequence of the operations that change something, undo included, driven through
the HTTP API. Three things hold all along:

1. No answer is a failure of the service's own (a 5xx).
2. Undoing the change just made leaves every table as it was before that change.
3. A refused operation (a 4xx) leaves every table untouched and logs no change.

And every operation of the API that changes something has a rule here, so a new one
cannot land without meeting them.
"""

import sqlite3
import tempfile
from base64 import b64encode
from collections.abc import Callable
from datetime import timedelta
from functools import wraps
from pathlib import Path
from typing import Any

import httpx2
from conftest import (
    BIZUM_RECEIVED,
    CAPTURE_TOKEN,
    CARD_PURCHASE,
    CARD_REFUND,
    NOW,
    Clock,
    card_purchase_line,
    demo_app,
    openbank_account_file,
)
from fastapi.testclient import TestClient
from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, rule
from pyrage import x25519  # type: ignore[import-untyped]

from aiberfinance.backups.backups import Backups
from aiberfinance.store import Store

type Tables = dict[str, list[tuple[Any, ...]]]
type Request = tuple[dict[str, Any], dict[str, Any] | None]  # path values, JSON body

UNDO = ("POST", "/api/changes/{change_id}/undo")
# The operations the rules below exercise, as the OpenAPI document names them.
OPERATIONS: set[tuple[str, str]] = set()

# Small numbers, so a drawn one often names a movement or a change that exists, and
# one payment often fits what another expense has left.
nth = st.integers(min_value=0, max_value=12)
# Openbank's line shapes, made up; None for a card purchase of the debit card.
LINE_TEXTS = [
    None,
    "BIZUM DE LUIS M P CONCEPTO Cena",
    "BIZUM A FAVOR DE ANA L G CONCEPTO: Regalo",
    "RECIBO SEGUROS EJEMPLO S.A. Nº RECIBO 0000111122 REF. MANDATO ES00ZZZ98765432A",
    "CARGO POR SERVICIO EJEMPLO",
]
cents = st.integers(min_value=1, max_value=3000)
then_undo = st.booleans()
ACCOUNTS = ["Efectivo", "Openbank", "No such account"]
EXPENSE_CATEGORIES = ["Alimentación", "Otros", "No such category"]
CATEGORIES = [*EXPENSE_CATEGORIES, "Otros ingresos"]
# The last is the advance notice of a direct debit by one of the merchants below.
ADVANCE_NOTICE = (
    "Te informamos de que recibirás un cargo por importe de 59,90 EUR de SUPERMERCADO "
    "EJEMPLO S.A. en tu cuenta acabada en  ***0000 el día 2026-11-16. +info: 900 000 "
    "000 o 910 000 000"
)
NOTICES = [CARD_PURCHASE, BIZUM_RECEIVED, CARD_REFUND, ADVANCE_NOTICE]
# Two that differ only in case collide; a blank one is refused.
RULE_TEXTS = ["SUPERMERCADO", "RESTAURANTE", "supermercado", " "]
# Rules are numbered from 1 and few are made, so a drawn one often exists.
rule_id = st.integers(min_value=1, max_value=5)
rule_amount = st.none() | cents
# The demo's categories are numbered from 1 to 12 (Piso last); new ones follow.
category_id = st.integers(min_value=1, max_value=16)
CATEGORY_NAMES = ["Mascotas", "Regalos", "mascotas", "Ocio"]


def written(amount_cents: int) -> str:
    """1240 -> '12,40', as a notice writes it."""
    return f"{amount_cents // 100},{amount_cents % 100:02}"


def operation(
    method: str, path: str, **drawn: st.SearchStrategy[Any]
) -> Callable[[Callable[..., Request]], Callable[..., None]]:
    """A rule that sends one operation: the function it wraps gives the request, and
    the machine sends it and holds the answer to what every answer must keep."""
    OPERATIONS.add((method, path))

    strategies: dict[str, st.SearchStrategy[Any]] = {"then_undo": then_undo, **drawn}

    def decorate(request: Callable[..., Request]) -> Callable[..., None]:
        @wraps(request)  # the rule keeps the name a failing sequence is printed with
        def send(self: "Changes", then_undo: bool, **values: Any) -> None:
            path_values, body = request(self, **values)
            self.send(method, path, path_values, body, then_undo)

        # mypy cannot tell a dict of strategies from rule's own keywords.
        made: Callable[..., None] = rule(**strategies)(send)  # type: ignore[call-overload]
        return made

    return decorate


class Changes(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self.folder = tempfile.TemporaryDirectory()
        self.store_path = Path(self.folder.name) / "store.db"
        # The backups were turned on in spring, so a restore test is due.
        clock = Clock()
        clock.now -= timedelta(days=200)
        backups = Backups(
            Store(self.store_path),
            Path(self.folder.name) / "backups",
            str(x25519.Identity.generate().to_public()),
        )
        self.client = TestClient(
            demo_app(self.store_path, clock=clock, backups=backups)
        )
        self.api = self.client.__enter__()
        clock.now = NOW
        self.movements: list[int] = []  # every one created, the deleted too
        self.changes: list[int] = []
        self.undos: set[int] = set()  # the changes that are an undo
        self.undone: set[int] = set()

    def teardown(self) -> None:
        self.client.__exit__(None, None, None)
        self.folder.cleanup()

    def movement(self, nth: int) -> int:
        """A movement's id; one that does not exist while there are none."""
        return self.movements[nth % len(self.movements)] if self.movements else 1

    def tables(self) -> tuple[Tables, Tables]:
        """Every row of every table, and apart those of the change log. SQLite's own
        bookkeeping tables are left out."""
        with sqlite3.connect(self.store_path) as connection:
            names = connection.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
            rows = {
                name: connection.execute(f"SELECT * FROM {name} ORDER BY 1").fetchall()
                for (name,) in names
            }
        return rows, {"change_log": rows.pop("change_log")}

    def request(self, method: str, path: str, body: Any = None) -> httpx2.Response:
        answer = self.api.request(
            method, path, json=body, headers={"X-Api-Token": CAPTURE_TOKEN}
        )
        assert answer.status_code < 500, answer.text
        return answer

    def send(
        self,
        method: str,
        path: str,
        path_values: dict[str, Any],
        body: dict[str, Any] | None,
        then_undo: bool,
    ) -> None:
        before, log_before = self.tables()
        answer = self.request(method, path.format(**path_values), body)
        if answer.status_code >= 400:
            assert self.tables() == (before, log_before), "a refusal changed the store"
            if (method, path) == UNDO:
                known = path_values["change_id"] in self.changes
                assert answer.status_code == (409 if known else 404)
            return
        told = answer.json()
        if "files" in told:  # an upload: one file, a change unless it was refused
            told = told["files"][0]
        if (method, path) == UNDO:
            change = path_values["change_id"]
            # An undo, or a change already undone, is never undone (PR #44).
            assert self.may_be_undone(path_values), "undid what cannot be undone"
            self.undone.add(change)
            self.undos.add(told["change_id"])
            self.changes.append(told["change_id"])
        elif "change_id" in told:
            self.changes.append(told["change_id"])
            # What an upload or a separation created can be separated, deleted...
            self.movements += told.get("movements_created", [])
            self.movements += (
                [told["movement_created"]] if "movement_created" in told else []
            )
            if then_undo:
                undo = self.request("POST", f"/api/changes/{told['change_id']}/undo")
                assert undo.status_code == 200, undo.text
                assert self.tables()[0] == before, "undo left the store changed"
                self.undone.add(told["change_id"])
                self.undos.add(undo.json()["change_id"])
                self.changes.append(undo.json()["change_id"])
        elif (created := told.get("id", told.get("movement_id"))) is not None:
            self.movements.append(created)
            # A new movement answers no change to undo: deleting it is its undo (PR #49).
            if then_undo:
                delete = self.request("DELETE", f"/api/movements/{created}")
                assert delete.status_code == 200, delete.text
                assert self.tables()[0] == before, "deleting it left the store changed"
                self.changes.append(delete.json()["change_id"])

    def may_be_undone(self, path_values: dict[str, Any]) -> bool:
        change = path_values["change_id"]
        return (
            change in self.changes
            and change not in self.undos
            and change not in self.undone
        )

    @operation(
        "POST",
        "/api/capture/notices",
        notice=st.sampled_from(NOTICES),
        # A fixed amount and two earlier months let a merchant repeat: a card to answer.
        amount=cents | st.just(849),
        merchant=st.sampled_from(["SUPERMERCADO", "RESTAURANTE"]),
        month=st.sampled_from(["09", "10", "11"]),
    )
    def capture_a_notice(
        self, notice: str, amount: int, merchant: str, month: str
    ) -> Request:
        for made_up in ("12,40", "25,00", "59,90"):
            notice = notice.replace(made_up, written(amount))
        text = notice.replace("SUPERMERCADO", merchant).replace("ZAPATERIA", merchant)
        text = text.replace("03/11", f"03/{month}")
        return {}, {"source": "openbank", "raw_text": text}

    @operation("POST", "/api/capture/cash", amount=cents)
    def capture_cash(self, amount: int) -> Request:
        return {}, {"amount_cents": amount, "memo": "Mercado"}

    @operation(
        "POST",
        "/api/movements",
        account=st.sampled_from(ACCOUNTS),
        amount=cents,
        money_in=st.booleans(),
        category=st.none() | st.sampled_from(CATEGORIES),
    )
    def enter_by_hand(
        self, account: str, amount: int, money_in: bool, category: str | None
    ) -> Request:
        return {}, {
            "account": account,
            "amount_cents": amount if money_in else -amount,
            "date": "2026-11-04",
            "category": category,
        }

    @operation("DELETE", "/api/movements/{movement_id}", movement=nth)
    def delete(self, movement: int) -> Request:
        return {"movement_id": self.movement(movement)}, None

    @operation("POST", "/api/movements/{movement_id}/confirm", movement=nth)
    def confirm(self, movement: int) -> Request:
        return {"movement_id": self.movement(movement)}, None

    @operation("POST", "/api/movements/{movement_id}/same-as", notice=nth, entered=nth)
    def same_as(self, notice: int, entered: int) -> Request:
        return {"movement_id": self.movement(notice)}, {
            "entered": self.movement(entered)
        }

    @operation(
        "POST",
        "/api/advance-notices/{notice_id}/accept",
        notice=st.integers(min_value=1, max_value=3),
        category=st.sampled_from(EXPENSE_CATEGORIES),
        frequency=st.sampled_from(["monthly", "yearly"]),
    )
    def accept_an_advance_notice(
        self, notice: int, category: str, frequency: str
    ) -> Request:
        return {"notice_id": notice}, {"category": category, "frequency": frequency}

    @operation(
        "POST",
        "/api/advance-notices/{notice_id}/ignore",
        notice=st.integers(min_value=1, max_value=3),
    )
    def ignore_an_advance_notice(self, notice: int) -> Request:
        return {"notice_id": notice}, None

    @operation(
        "POST",
        "/api/repeat-suggestions/dismiss",
        merchant=st.sampled_from(["SUPERMERCADO", "RESTAURANTE"]),
    )
    def dismiss_a_repeat_suggestion(self, merchant: str) -> Request:
        # A refusal changes nothing, and a «No» that is accepted must be undone.
        return {}, {"merchant": merchant}

    @operation("POST", "/api/movements/{movement_id}/not-same", notice=nth, entered=nth)
    def not_same(self, notice: int, entered: int) -> Request:
        return {"movement_id": self.movement(notice)}, {
            "entered": self.movement(entered)
        }

    @operation(
        "PUT",
        "/api/movements/{movement_id}/splits",
        movement=nth,
        choice=st.sampled_from(CATEGORIES) | nth,
        note=st.none() | st.just("Con Ana"),
    )
    def choose(self, movement: int, choice: str | int, note: str | None) -> Request:
        chosen = (
            {"category": choice}
            if isinstance(choice, str)
            else {"refund_of": self.movement(choice)}
        )
        return {"movement_id": self.movement(movement)}, {**chosen, "note": note}

    @operation(
        "PUT",
        "/api/movements/{movement_id}/transfer",
        movement=nth,
        account=st.sampled_from(ACCOUNTS),
    )
    def turn_into_a_transfer(self, movement: int, account: str) -> Request:
        return {"movement_id": self.movement(movement)}, {"account": account}

    @operation(
        "PUT",
        "/api/movements/{movement_id}/expected-refund",
        movement=nth,
        expected=st.fixed_dictionaries({})
        | st.fixed_dictionaries({"fraction": st.sampled_from(["1/2", "2/3", "3/4"])})
        | st.fixed_dictionaries({"amount_cents": cents}),
    )
    def expect_a_refund(self, movement: int, expected: dict[str, Any]) -> Request:
        return {"movement_id": self.movement(movement)}, expected

    @operation(
        "POST",
        "/api/rules",
        text=st.sampled_from(RULE_TEXTS),
        amount=rule_amount,
        category=st.sampled_from(EXPENSE_CATEGORIES),
    )
    def create_a_rule(self, text: str, amount: int | None, category: str) -> Request:
        return {}, {"match_text": text, "amount_cents": amount, "category": category}

    @operation(
        "PATCH",
        "/api/rules/{rule_id}",
        rule=rule_id,
        changes=st.fixed_dictionaries(
            {},
            optional={
                "match_text": st.sampled_from(RULE_TEXTS),
                "amount_cents": rule_amount,
                "category": st.sampled_from(EXPENSE_CATEGORIES),
                "display_name": st.none() | st.just("Supermercado Ejemplo"),
            },
        ),
    )
    def change_a_rule(self, rule: int, changes: dict[str, Any]) -> Request:
        return {"rule_id": rule}, changes

    @operation(
        "POST",
        "/api/accounts",
        name=st.sampled_from(["Ahorro", "ahorro", "Efectivo"]),
        bank=st.sampled_from([None, "ahorrobank", "openbank"]),
        opening=st.integers(min_value=-5000, max_value=5000),
    )
    def add_an_account(self, name: str, bank: str | None, opening: int) -> Request:
        return {}, {
            "name": name,
            "kind": "bank",
            "bank": bank,
            "start_date": "2026-11-01",
            "opening_balance_cents": opening,
        }

    @operation(
        "PATCH",
        "/api/accounts/{account_id}",
        account=st.integers(min_value=1, max_value=6),
        changes=st.fixed_dictionaries(
            {},
            optional={
                "name": st.sampled_from(["Ahorro", "Efectivo", "Caja"]),
                "start_date": st.sampled_from(["2026-10-01", "2026-11-04"]),
                "opening_balance_cents": st.integers(min_value=-5000, max_value=5000),
            },
        ),
    )
    def change_an_account(self, account: int, changes: dict[str, Any]) -> Request:
        return {"account_id": account}, changes

    @operation(
        "PATCH",
        "/api/assets/{asset_id}",
        asset=st.integers(min_value=1, max_value=2),  # the demo has one flat
        figures=st.fixed_dictionaries(
            {},
            optional={
                "capital_cents": st.none() | cents,
                "deposit_cents": st.none() | cents,
            },
        ),
    )
    def write_the_flats_figures(self, asset: int, figures: dict[str, Any]) -> Request:
        return {"asset_id": asset}, figures

    @operation(
        "PUT",
        "/api/assets/{asset_id}/loan-balances/{day}",
        asset=st.integers(min_value=1, max_value=2),
        day=st.sampled_from(["2026-03-01", "2026-09-01"]),  # often a date that has one
        amount=cents,
    )
    def write_a_loan_balance(self, asset: int, day: str, amount: int) -> Request:
        return {"asset_id": asset, "day": day}, {"amount_cents": amount}

    @operation(
        "POST",
        "/api/cards",
        account=st.integers(min_value=1, max_value=6),
        digits=st.sampled_from([None, "4821", "0001", "12"]),
    )
    def add_a_card(self, account: int, digits: str | None) -> Request:
        return {}, {
            "account_id": account,
            "kind": "credit",
            "name": "Segunda tarjeta",
            "last4": digits,
            "start_date": "2026-11-01",
            "opening_cents": 8647,
        }

    @operation(
        "PATCH",
        "/api/cards/{card_id}",
        card=st.integers(min_value=1, max_value=7),
        changes=st.fixed_dictionaries(
            {},
            optional={
                "name": st.sampled_from(["Una", "Otra"]),
                "opening_cents": st.integers(min_value=0, max_value=5000),
            },
        ),
    )
    def change_a_card(self, card: int, changes: dict[str, Any]) -> Request:
        return {"card_id": card}, changes

    @operation(
        "POST",
        "/api/categories",
        name=st.sampled_from(CATEGORY_NAMES),
        kind=st.sampled_from(["expense", "income"]),
        cap=st.none() | cents,
    )
    def add_a_category(self, name: str, kind: str, cap: int | None) -> Request:
        return {}, {
            "name": name,
            "kind": kind,
            "description": "Made up.",
            "cap_cents": cap,
        }

    @operation(
        "PATCH",
        "/api/categories/{category_id}",
        category=category_id,
        changes=st.fixed_dictionaries(
            {},
            optional={
                "name": st.sampled_from(CATEGORY_NAMES),
                "description": st.just("Described."),
            },
        ),
    )
    def change_a_category(self, category: int, changes: dict[str, Any]) -> Request:
        return {"category_id": category}, changes

    @operation(
        "PUT",
        "/api/categories/{category_id}/cap",
        category=category_id,
        amount=cents,
        month=st.sampled_from(["2026-09", "2026-11", "2026-12"]),
    )
    def cap_a_category(self, category: int, amount: int, month: str) -> Request:
        return {"category_id": category}, {"amount_cents": amount, "from_month": month}

    @operation(
        "POST",
        "/api/categories/{category_id}/retire",
        category=category_id,
        into=category_id,
    )
    def retire_a_category(self, category: int, into: int) -> Request:
        return {"category_id": category}, {"merge_into": into}

    @operation("DELETE", "/api/rules/{rule_id}", rule=rule_id)
    def delete_a_rule(self, rule: int) -> Request:
        return {"rule_id": rule}, None

    @operation(
        "POST",
        "/api/movements/{movement_id}/recurring",
        movement=nth,
        frequency=st.sampled_from(["monthly", "yearly"]),
    )
    def mark_as_recurring(self, movement: int, frequency: str) -> Request:
        return {"movement_id": self.movement(movement)}, {"frequency": frequency}

    @operation(
        "POST",
        "/api/recurring",
        text=st.sampled_from(RULE_TEXTS),
        frequency=st.sampled_from(["monthly", "yearly"]),
        month=st.none() | st.integers(min_value=1, max_value=12),
        account=st.sampled_from(ACCOUNTS),
    )
    def add_a_recurring_payment(
        self, text: str, frequency: str, month: int | None, account: str
    ) -> Request:
        return {}, {
            "match_text": text,
            "amount_cents": 1000,
            "frequency": frequency,
            "month": month,
            "day": 5,
            "category": "Otros",
            "account": account,
        }

    @operation(
        "PATCH",
        "/api/recurring/{rule_id}",
        rule=rule_id,
        changes=st.fixed_dictionaries(
            {},
            optional={
                "day": st.integers(min_value=1, max_value=31),
                "frequency": st.sampled_from(["monthly", "yearly"]),
                "month": st.none() | st.integers(min_value=1, max_value=12),
                "account": st.sampled_from(ACCOUNTS),
                "category": st.sampled_from(EXPENSE_CATEGORIES),
            },
        ),
    )
    def change_a_recurring_payment(self, rule: int, changes: dict[str, Any]) -> Request:
        return {"rule_id": rule}, changes

    @operation(
        "POST",
        "/api/recurring/{rule_id}/stop",
        rule=rule_id,
        month=st.sampled_from(["2026-10", "2026-11", "2026-12"]),
    )
    def stop_a_recurring_payment(self, rule: int, month: str) -> Request:
        return {"rule_id": rule}, {"month": month}

    @operation(
        "POST",
        "/api/statements/previews/{preview_id}/accept",
        # Approving saves a template and may create an account, which undo does not take
        # back (it undoes the upload); with no AI here no file awaits approval, so this
        # only holds that a refused approval leaves every table as it was.
        then_undo=st.just(False),
        preview=st.integers(min_value=1, max_value=3),
    )
    def approve_a_format(self, preview: int) -> Request:
        return {"preview_id": preview}, {"account": "Openbank"}

    @operation(
        "PUT",
        "/api/statement-lines/{line_id}/kind",
        line=st.integers(min_value=1, max_value=3),
        kind=st.sampled_from(["settlement", "topup"]),
    )
    def mark_a_line(self, line: int, kind: str) -> Request:
        return {"line_id": line}, {"kind": kind}

    @operation(
        "POST",
        "/api/statements",
        lines=st.lists(
            st.tuples(cents, st.booleans(), st.sampled_from(LINE_TEXTS)), max_size=3
        ),
    )
    def upload_a_statement(self, lines: list[tuple[int, bool, str | None]]) -> Request:
        """Lines of the amounts drawn for the notices and hand entries, so they join;
        those that do not join become movements, which search the pending payments."""
        written_lines = [
            card_purchase_line("03/11/2026", "SUPERMERCADO", sign, "1,37")
            if text is None
            else ("05/11/2026", "04/11/2026", text, sign, "1,37")
            for sign, text in (
                (("" if money_in else "-") + written(a), text)
                for a, money_in, text in lines
            )
        ]
        content = openbank_account_file(*written_lines)
        return {}, {
            "files": [{"name": "extracto.xls", "content": b64encode(content).decode()}]
        }

    @operation("POST", "/api/movements/{movement_id}/unjoin", movement=nth)
    def separate(self, movement: int) -> Request:
        return {"movement_id": self.movement(movement)}, None

    @operation("POST", "/api/movements/{movement_id}/join", movement=nth, line=nth)
    def join_by_hand(self, movement: int, line: int) -> Request:
        # Lines are numbered from 1 and an upload brings a few: one often exists.
        return {"movement_id": self.movement(movement)}, {"line_id": line + 1}

    @operation(
        "PUT",
        "/api/movements/{movement_id}/account",
        movement=nth,
        account=st.sampled_from(ACCOUNTS),
    )
    def move_to_account(self, movement: int, account: str) -> Request:
        return {"movement_id": self.movement(movement)}, {"account": account}

    @operation("POST", "/api/backups/tested")
    def mark_a_backup_tested(self) -> Request:
        return {}, None

    @operation("POST", "/api/backups/confirm")
    def confirm_a_backup(self) -> Request:
        # No backup has it: a confirmation is the workflow engine's, and nothing to undo.
        return {}, {"sha256": "0" * 64}

    @operation(*UNDO, change=nth)
    def undo(self, change: int) -> Request:
        # One past the last made too: a change that does not exist.
        return {
            "change_id": (self.changes + [len(self.changes) + 1000])[
                change % (len(self.changes) + 1)
            ]
        }, None


TestAnySequenceOfChanges = Changes.TestCase
TestAnySequenceOfChanges.settings = settings(stateful_step_count=30)


def test_every_operation_that_changes_something_has_a_rule(api: TestClient) -> None:
    changing = {
        (method.upper(), path)
        for path, operations in api.get("/openapi.json").json()["paths"].items()
        for method in operations
        if method in ("post", "put", "patch", "delete")
    }

    # Adding an asset is no change to undo: nothing removes an asset either. Nor is which
    # devices get reminders: each one's switch turns them off again.
    not_undone = {
        ("POST", "/api/assets"),
        ("POST", "/api/reminders/devices"),
        ("DELETE", "/api/reminders/devices/{device}"),
    }
    assert changing - not_undone == OPERATIONS, (
        "give each operation that changes something a rule in the machine above, so "
        "undo is tried against it"
    )
