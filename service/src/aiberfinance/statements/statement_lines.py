"""A statement line the owner marks by hand as the credit card's settlement or the virtual
card's top-up (ADR 0004): a wording the code does not know would otherwise stay an
expense. The line keeps its place in the statement and loses its movement."""

from datetime import datetime
from typing import Any

from aiberfinance.ai.port import AI
from aiberfinance.changes.schemas import Change
from aiberfinance.movements.movements import euros, on_removal, on_settle
from aiberfinance.shared.bounds import Id
from aiberfinance.statements.schemas import LineKind
from aiberfinance.store import Store


class NoSuchLine(Exception):
    pass


class CannotMark(Exception):
    pass


_REFUSALS = {
    "not_normal": "Esa línea ya está marcada como liquidación, carga o descarga.",
    "no_card": "La cuenta de esa línea no tiene una sola tarjeta de esa clase.",
    "paired": "Esa línea es una transferencia con un movimiento de otro banco, que se borraría con ella.",
    "not_its_own": (
        "Esa línea está junta con un movimiento que no creó ella: sepárala antes."
    ),
}


def _name(kind: str, cents: int) -> str:
    if kind == "settlement":
        return "liquidación de la tarjeta"
    # Money that comes into the account is money taken back from the virtual card.
    return f"{'descarga' if cents > 0 else 'carga'} de la tarjeta virtual"


def mark_line(
    store: Store, line_id: Id, marked: LineKind, now: datetime, ai: AI | None = None
) -> Change:
    """Mark the line; the movement it created goes, and undo puts both back."""

    def said(line: dict[str, Any]) -> str:
        return (
            f"Marcada como {_name(marked.kind, line['amount_cents'])} la línea "
            f"«{line['text']}» de {euros(abs(line['amount_cents']))}."
        )

    done = store.mark_line(
        line_id,
        marked.kind,
        summary=said,
        changed_at=now,
        redirect=on_removal(ai),
        settle=on_settle(ai),
    )
    if done == "no_line":
        raise NoSuchLine("Esa línea no existe.")
    if isinstance(done, str):
        raise CannotMark(_REFUSALS[done])
    change_id, summary = done
    return Change(change_id=change_id, summary=summary)
