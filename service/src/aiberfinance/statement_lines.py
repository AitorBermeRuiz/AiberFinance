"""A statement line the owner marks by hand as the credit card's settlement or the virtual
card's top-up (ADR 0004): a wording the code does not know would otherwise stay an
expense. The line keeps its place in the statement and loses its movement."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from aiberfinance.ai.port import AI
from aiberfinance.changes.changes import Change
from aiberfinance.movements.movements import euros, on_removal
from aiberfinance.shared.bounds import Id
from aiberfinance.store import Store


class NoSuchLine(Exception):
    pass


class CannotMark(Exception):
    pass


class LineKind(BaseModel):
    """What the line is: the settlement of the credit card or the top-up of the virtual
    card."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["settlement", "topup"]


_NAMES = {
    "settlement": "liquidación de la tarjeta",
    "topup": "carga de la tarjeta virtual",
}
_REFUSALS = {
    "not_normal": "Esa línea ya está marcada como liquidación o como carga.",
    "no_card": "La cuenta de esa línea no tiene una sola tarjeta de esa clase.",
    "paired": "Esa línea es una transferencia con un movimiento de otro banco, que se borraría con ella.",
    "not_its_own": (
        "Esa línea está junta con un movimiento que no creó ella: sepárala antes."
    ),
}


def mark_line(
    store: Store, line_id: Id, marked: LineKind, now: datetime, ai: AI | None = None
) -> Change:
    """Mark the line; the movement it created goes, and undo puts both back."""

    def said(line: dict[str, Any]) -> str:
        return (
            f"Marcada como {_NAMES[marked.kind]} la línea «{line['text']}» de "
            f"{euros(abs(line['amount_cents']))}."
        )

    done = store.mark_line(
        line_id, marked.kind, summary=said, changed_at=now, redirect=on_removal(ai)
    )
    if done == "no_line":
        raise NoSuchLine("Esa línea no existe.")
    if isinstance(done, str):
        raise CannotMark(_REFUSALS[done])
    change_id, summary = done
    return Change(change_id=change_id, summary=summary)
