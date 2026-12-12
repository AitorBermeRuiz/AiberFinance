"""Generates the demo store.

The made-up start-up data plus about three years of made-up card purchases, the most
recent ones still pending.

    uv run python demo/generate.py [--seed N] PATH
"""

import argparse
import random
from datetime import date, datetime, time, timedelta
from pathlib import Path

from aiberfinance.notice_reader import MADRID
from aiberfinance.proposals import propose_expense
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


def generate(path: Path, seed: int, today: date) -> None:
    """The same seed and day give the same store. Purchases end the day before today:
    today is not over yet."""
    if path.exists():  # never on top of a store: it could be a real one
        raise FileExistsError(f"{path} already exists")
    rng = random.Random(seed)
    store = Store(path)
    store.open(STARTUP_DATA)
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
