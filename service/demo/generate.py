"""Generates the demo store.

The made-up start-up data plus about three years of made-up card purchases, the most
recent ones still pending, and one Openbank statement that covers the debit card's
purchases of the complete months since the account started: last month is squared, this
one is not and neither is CaixaBank's. The year and a half before the purchases holds Sheets
totals, as the old spreadsheet's months are loaded.

    uv run python demo/generate.py [--seed N] PATH
"""

import argparse
import base64
import random
from datetime import date, datetime, time, timedelta
from pathlib import Path

from aiberfinance.recurring.recurring import add_recurring
from aiberfinance.recurring.schemas import NewRecurring
from aiberfinance.rules.proposals import propose_expense
from aiberfinance.rules.rules import create_rule
from aiberfinance.rules.schemas import NewRule
from aiberfinance.shared.clock import MADRID
from aiberfinance.statements.schemas import StatementFile, StatementUpload
from aiberfinance.statements.statements import upload_statements
from aiberfinance.store import Store

STARTUP_DATA = Path(__file__).with_name("startup.sql")
DAYS = 3 * 365
PENDING = 8  # the most recent purchases, still waiting in the inbox

# The start-up cards by bank and last four digits, and the weight of each one: how
# often it pays.
CARDS = (
    ("openbank", "0000", 6),
    ("openbank", "0001", 3),
    ("openbank", "0002", 1),
    ("caixabank", "0003", 2),
)

# The recurring payments: text a charge brings, name, category, cost in cents, day of the
# month and, for a yearly one, its month; and the account that pays it. The first three are
# paid by the debit card each month or year; the direct debit only arrives with the
# CaixaBank statement, which the demo has not uploaded, so it is always expected.
RECURRING = (
    ("PRESTAMO EJEMPLO ES", "Préstamo", "Piso", 23318, 1, None, "Openbank"),
    ("STREAMING EJEMPLO ES", "Streaming", "Suscripciones", 1299, 2, None, "Openbank"),
    ("SEGURO PISO EJEMPLO ES", "Seguro del piso", "Piso", 4127, 3, None, "Openbank"),
    ("COMUNIDAD EJEMPLO ES", "Comunidad", "Piso", 1350, 5, None, "Openbank"),
    ("SEGURO EJEMPLO ES", "Seguro", "Hogar", 18900, 15, 3, "Openbank"),
    ("AYUNTAMIENTO EJEMPLO ES", "IBI", "Piso", 28763, 16, 5, "Openbank"),
    ("RECIBO LUZ EJEMPLO", "Luz", "Hogar", 5400, 12, None, "CaixaBank"),
)

# One more, never charged. Due on the 1st, the demo's statement, which reaches the 6th of this
# month, is five days past it: it reads «No llegó».
MISSED = ("ACADEMIA EJEMPLO ES", "Academia", "Formación", 4350, 1, None, "Openbank")

# Category, merchant as a notice writes it, cheapest and dearest purchase in cents,
# and its weight: how often it is bought. None is in Otros: the end-to-end test tells
# its own purchase by it.
MERCHANTS = (
    ("Alimentación", "SUPERMERCADO EJEMPLO ES", 800, 9500, 20),
    ("Alimentación", "FRUTERIA EJEMPLO CIUDAD EJEMP ES", 300, 2500, 8),
    ("Alimentación", "PANADERIA EJEMPLO ES", 150, 900, 8),
    ("Transporte", "GASOLINERA EJEMPLO ES", 2500, 7000, 4),
    ("Transporte", "METRO EJEMPLO ES", 150, 1500, 8),
    ("Transporte", "APARCAMIENTO EJEMPLO ES", 200, 1800, 3),
    ("Ocio", "RESTAURANTE EJEMPLO ES", 1200, 6500, 7),
    ("Ocio", "BAR EJEMPLO ES", 250, 2500, 10),
    ("Ocio", "CINES EJEMPLO ES", 700, 2200, 2),
    ("Hogar", "FERRETERIA EJEMPLO ES", 400, 6000, 3),
    ("Hogar", "MUEBLES EJEMPLO ES", 1500, 25000, 1),
    ("Ropa", "MODA EJEMPLO ES", 1500, 12000, 3),
    ("Ropa", "ZAPATERIA EJEMPLO ES", 2500, 11000, 1),
    ("Formación", "LIBRERIA EJEMPLO ES", 900, 4500, 2),
    ("Formación", "WWW.CURSOS-EJEMPLO.COM LU", 1000, 9000, 1),
    ("Suscripciones", "SERVICIO.EJEMPLO/BILL CORK IE", 499, 1799, 3),
    ("Suscripciones", "WWW.MUSICA-EJEMPLO.COM LU", 999, 1099, 1),
    ("Cuidado personal", "FARMACIA EJEMPLO ES", 300, 4000, 4),
    ("Cuidado personal", "PELUQUERIA EJEMPLO ES", 1400, 3500, 1),
)


SHEETS_MONTHS = (
    18  # so there is a year with nothing else and one shared with the purchases
)
# What each Sheets month holds: a category and its cheapest and dearest total in cents. The
# flat is not in them.
SHEETS_EXPENSES = (
    ("Alimentación", 28000, 46000),
    ("Transporte", 6000, 15000),
    ("Ocio", 9000, 26000),
    ("Hogar", 2000, 14000),
    ("Suscripciones", 1299, 3500),
)
SHEETS_SALARY = (142000, 151000)


def generate(path: Path, seed: int, today: date) -> None:
    """The same seed and day give the same store. Purchases end the day before today:
    today is not over yet."""
    if path.exists():  # never on top of a store: it could be a real one
        raise FileExistsError(f"{path} already exists")
    rng = random.Random(seed)
    store = Store(path)
    store.open(STARTUP_DATA)
    _raise_a_cap(store, today)
    cards = [_card(store, bank, last4) for bank, last4, _ in CARDS]
    card_weights = [weight for *_, weight in CARDS]
    merchant_weights = [weight for *_, weight in MERCHANTS]
    # From none to three purchases a day, oldest first.
    moments = sorted(
        datetime.combine(
            today - timedelta(days=days_ago),
            time(rng.randrange(8, 23), rng.randrange(60)),
        )
        for days_ago in range(1, DAYS + 1)
        for _ in range(rng.choice((0, 1, 1, 2, 2, 3)))
    )
    first_pending = len(moments) - PENDING
    debit_card, openbank = _card(store, "openbank", "0000")
    (start,) = [a["start_date"] for a in store.bank_accounts() if a["id"] == openbank]
    month_start = today.replace(day=1)
    on_statement: list[tuple[date, str, int]] = []  # day, merchant, cost
    for position, moment in enumerate(moments):
        card_id, account_id = rng.choices(cards, card_weights)[0]
        category, merchant, cheapest, dearest, _ = rng.choices(
            MERCHANTS, merchant_weights
        )[0]
        # The pending ones are proposed as a captured notice is; the history before
        # them came without a proposal.
        pending = position >= first_pending
        cost = rng.randint(cheapest, dearest)
        proposal = (
            propose_expense(
                store,
                merchant=merchant,
                memo=None,
                cost_cents=cost,
                day=moment.date(),
            )
            if pending
            else None
        )
        store.add_movement(
            account_id=account_id,
            card_id=card_id,
            day=moment.date(),
            time=f"{moment:%H:%M}",
            amount_cents=-cost,
            source="captured",
            merchant=merchant,
            category=proposal.category if proposal else category,
            basis=proposal.basis if proposal else None,
            status="pending" if pending else "confirmed",
            created_at=moment,  # its notice arrives as it is paid
        )
        if (
            card_id == debit_card
            and start <= moment.date().isoformat() < month_start.isoformat()
        ):
            on_statement.append((moment.date(), merchant, cost))
    on_statement += _recurring_history(
        store, today, moments[first_pending].date(), debit_card, openbank, start
    )
    _flat_history(store, today, moments[first_pending].date())
    # Numbers of its own, so the purchases stay as they are.
    _sheets_totals(store, random.Random(seed), before=moments[0].date())
    on_statement.sort(key=lambda purchase: purchase[0])
    if on_statement:
        # Downloaded on the 6th: it reaches the 5th of the month.
        upload_statements(
            store,
            statement(on_statement, downloaded=month_start.replace(day=6)),
            datetime.combine(today, time(12), tzinfo=MADRID),
        )


def _recurring_history(
    store: Store, today: date, until: date, card_id: int, account_id: int, start: str
) -> list[tuple[date, str, int]]:
    """Charge each recurring payment the debit card pays on its day of every month (or
    year) of the history before until (the pending purchases stay the latest), then add
    the recurring payments themselves, expected from this month. Answers the card's
    charges of complete months, for the statement."""
    charged = []
    for text, _, category, cost, day, month, account in RECURRING:
        if account != "Openbank":
            continue
        for days_ago in range(DAYS, 0, -1):
            on = today - timedelta(days=days_ago)
            if (
                on >= until
                or on.day != day
                or (month is not None and on.month != month)
            ):
                continue
            store.add_movement(
                account_id=account_id,
                card_id=card_id,
                day=on,
                time="10:00",
                amount_cents=-cost,
                source="captured",
                merchant=text,
                category=category,
                basis=None,
                status="confirmed",
                created_at=datetime.combine(on, time(10)),
            )
            if start <= on.isoformat() < today.replace(day=1).isoformat():
                charged.append((on, text, cost))
    now = datetime.combine(today, time(12), tzinfo=MADRID)
    for text, name, category, cost, day, month, account in (*RECURRING, MISSED):
        add_recurring(
            store,
            NewRecurring(
                match_text=text,
                display_name=name,
                amount_cents=cost,
                frequency="monthly" if month is None else "yearly",
                month=month,
                day=day,
                category=category,
                account=account,
            ),
            now,
            None,
        )
    return charged


TENANT = "Carmen Vidal R."  # not the contact the end-to-end tests receive Bizums from
RENT_CENTS = 64000
RENT_DAY = 4
NO_RENT_MONTHS_AGO = 3  # the month the tenant did not pay
ADVANCED_BILL_MONTHS_AGO = 5  # the month the owner advances a bill the tenant pays back


def _flat_history(store: Store, today: date, until: date) -> None:
    """The flat's side of the history: the tenant's income rule (contact only), the rent
    on the 4th of every month but one, and one month in which the owner advances a bill
    and the tenant pays it back, all before `until` (the pending purchases stay the
    latest). The flat's payments are recurring payments, charged above; all of it lands
    in CaixaBank, which the demo's statement leaves out."""
    now = datetime.combine(today, time(12), tzinfo=MADRID)
    create_rule(
        store,
        NewRule(
            kind="income", match_text=TENANT, category="Rentas", asset="Piso Ejemplo"
        ),
        now,
        None,
    )
    (asset,) = [a["id"] for a in store.assets()]
    card, account = _card(store, "caixabank", "0003")
    first_day = today - timedelta(days=DAYS)
    for months_ago in range(DAYS // 30 + 1):
        index = today.year * 12 + today.month - 1 - months_ago
        month = date(index // 12, index % 12 + 1, 1)
        rent_day = month.replace(day=RENT_DAY)
        if first_day <= rent_day < until and months_ago != NO_RENT_MONTHS_AGO:
            store.add_movement(
                account_id=account,
                card_id=None,
                day=rent_day,
                time="09:00",
                amount_cents=RENT_CENTS,
                source="captured",
                contact=TENANT,
                category="Rentas",
                asset_id=asset,
                basis=None,
                status="confirmed",
                created_at=datetime.combine(rent_day, time(9)),
            )
        if months_ago == ADVANCED_BILL_MONTHS_AGO:
            bill = month.replace(day=12)
            bill_id = store.add_movement(
                account_id=account,
                card_id=card,
                day=bill,
                time="18:00",
                amount_cents=-6200,
                source="captured",
                merchant="LUZ DEL PISO EJEMPLO ES",
                category="Piso",
                basis=None,
                status="confirmed",
                created_at=datetime.combine(bill, time(18)),
            )
            paid_back = month.replace(day=20)
            store.add_movement(
                account_id=account,
                card_id=None,
                day=paid_back,
                time="10:00",
                amount_cents=6200,
                source="captured",
                contact=TENANT,
                category=None,
                refund_of=bill_id,
                basis=None,
                status="confirmed",
                created_at=datetime.combine(paid_back, time(10)),
            )


def _sheets_totals(store: Store, rng: random.Random, before: date) -> None:
    """One movement per category and month, dated on the 1st, in the months that end before
    the one of the first purchase."""
    _, account = _card(store, "openbank", "0000")
    for months_ago in range(SHEETS_MONTHS, 0, -1):
        index = before.year * 12 + before.month - 1 - months_ago
        month = date(index // 12, index % 12 + 1, 1)
        totals = [(c, -rng.randint(low, high)) for c, low, high in SHEETS_EXPENSES]
        for category, cents in [*totals, ("Nómina", rng.randint(*SHEETS_SALARY))]:
            store.add_movement(
                account_id=account,
                card_id=None,
                day=month,
                time=None,
                amount_cents=cents,
                source="sheets",
                category=category,
                basis=None,
                status="confirmed",
                created_at=datetime.combine(before, time(12)),
            )


def _raise_a_cap(store: Store, today: date) -> None:
    """Ocio's cap changes a year ago, so past months visibly keep their own."""
    month = (today.replace(day=1) - timedelta(days=365)).strftime("%Y-%m")
    store.set_cap("Ocio", month, 24175)


def statement(
    purchases: list[tuple[date, str, int]], downloaded: date
) -> StatementUpload:
    """The upload of one Openbank file with the debit card's purchases (day, merchant, cost
    in cents; oldest first), each booked the day it was paid."""
    balance = 1_000_000
    rows = []
    for day, merchant, cost in purchases:  # oldest first, then written newest first
        balance -= cost
        text = f"Apple pay: COMPRA EN {merchant}, CON LA TARJETA : 4000123456780000 EL {day.isoformat()}"
        rows.append((day.strftime("%d/%m/%Y"), text, _euros(-cost), _euros(balance)))
    table = "".join(
        f"<tr><td/>{_cells(day, day, text.ljust(100), amount, after)}</tr>"
        for day, text, amount, after in reversed(rows)
    )
    header = "".join(
        f"<td/><td><b>{name}</b></td>"
        for name in ("Fecha Operación", "Fecha Valor", "Concepto", "Importe", "Saldo")
    )
    page = (
        '<html><head><meta http-equiv="Content-Type" content="text/html; charset=iso-8859-1" />'
        f"</head><body><table><tr><td/><td>Fecha de descarga: <b>{downloaded:%d/%m/%Y} 9:30h</b></td></tr>"
        f"<tr>{header}</tr>{table}</table></body></html>"
    )
    return StatementUpload(
        files=[
            StatementFile(
                name="Movimientos_Cuentas_OpenBank.xls",
                content=base64.b64encode(page.encode("iso-8859-1")),
            )
        ]
    )


def _cells(*values: str) -> str:
    """Each value in a cell, then the empty cell Openbank leaves after it."""
    return "".join(f"<td>{value}</td><td/>" for value in values)


def _euros(cents: int) -> str:
    """'-1.087,30' as the bank writes an amount."""
    whole, decimals = divmod(abs(cents), 100)
    return f"{'-' if cents < 0 else ''}{whole:,}".replace(",", ".") + f",{decimals:02d}"


def _card(store: Store, bank: str, last4: str) -> tuple[int, int]:
    card = store.card_by_last4(bank, last4)
    if card is None:
        raise LookupError(f"the start-up data has no {bank} card ending in {last4}")
    return card


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", type=Path, help="where to write the store")
    parser.add_argument(
        "--seed", type=int, default=1, help="another seed, another store (default: 1)"
    )
    parser.add_argument(
        "--today",
        type=date.fromisoformat,
        default=datetime.now(MADRID).date(),
        help="the day the store is generated on, YYYY-MM-DD (default: today)",
    )
    arguments = parser.parse_args()
    generate(arguments.path, arguments.seed, arguments.today)
