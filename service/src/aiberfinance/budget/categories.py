"""Categories: adding, renaming, describing, capping and retiring them by merging."""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from aiberfinance.changes.schemas import Change
from aiberfinance.movements.movements import euros
from aiberfinance.shared.bounds import Id, PositiveCents
from aiberfinance.store import Store
from aiberfinance.store.base import RENTAS

Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
# 'YYYY-MM', the year from 1000: a MONTH with days to it.
FromMonth = Annotated[str, Field(pattern=r"^[1-9]\d{3}-(0[1-9]|1[0-2])$")]


class NewCategory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Text
    kind: Literal["expense", "income"]
    description: Text  # what the AI reads to classify, and the owner on hover
    cap_cents: PositiveCents | None = None  # an expense category's, from this month
    # False: what is in it counts in no expense, income, budget or asset figure, only
    # in balances (a deposit that passes through the bank).
    counts_in_totals: bool = True


class CategoryPatch(BaseModel):
    """What changes; what it leaves out stays."""

    model_config = ConfigDict(extra="forbid")

    name: Text | None = None
    description: Text | None = None


class NewCap(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount_cents: PositiveCents
    from_month: FromMonth


class Retirement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    merge_into: (
        Id  # another category of the same kind, which takes its splits and rules
    )


class NoSuchCategory(Exception):
    pass


class CannotChangeCategory(Exception):
    pass


class InvalidCategory(Exception):
    pass


class CategoryRetired(Exception):
    """A write that names a category retired since the screen read it."""

    def __init__(self, name: str) -> None:
        super().__init__(f"«{name}» se ha retirado: elige otra categoría.")


def add_category(store: Store, new: NewCategory, now: datetime) -> Change:
    if new.kind == "expense" and new.counts_in_totals and new.cap_cents is None:
        raise InvalidCategory("Una categoría de gasto necesita su tope.")
    if (new.kind == "income" or not new.counts_in_totals) and new.cap_cents is not None:
        raise InvalidCategory(
            "Una categoría de ingresos, o que no cuenta en ningún total, no tiene tope."
        )
    month = now.strftime("%Y-%m")
    cap = (month, new.cap_cents) if new.cap_cents is not None else None
    summary = f"Añadida la categoría «{new.name}»" + (
        f" con un tope de {euros(new.cap_cents)}." if new.cap_cents is not None else "."
    )
    outcome = store.add_category(
        name=new.name,
        kind=new.kind,
        description=new.description,
        counts_in_totals=new.counts_in_totals,
        cap=cap,
        summary=summary,
        changed_at=now,
    )
    if outcome == "name_taken":
        raise CannotChangeCategory(_name_taken(new.name))
    return Change(change_id=outcome, summary=summary)


def change_category(
    store: Store, category_id: int, patch: CategoryPatch, now: datetime
) -> Change:
    """Fixed categories keep their name: the code names Otros, and Piso is the flat's."""
    current = _read(store, category_id)
    renamed = patch.name is not None and patch.name != current["name"]
    described = (
        patch.description is not None and patch.description != current["description"]
    )
    if not (renamed or described):
        raise InvalidCategory("No hay nada que cambiar.")
    if renamed and current["fixed"]:
        raise CannotChangeCategory(_fixed(current["name"], "cambiar de nombre"))
    summary = _change_summary(current["name"], patch.name, renamed, described)
    outcome = store.change_category(
        category_id,
        name=patch.name,
        description=patch.description,
        summary=summary,
        changed_at=now,
    )
    if outcome == "no_category":
        raise NoSuchCategory(_NO_SUCH)
    if outcome == "name_taken":
        raise CannotChangeCategory(_name_taken(patch.name or ""))
    return Change(change_id=outcome, summary=summary)


def set_cap(store: Store, category_id: int, cap: NewCap, now: datetime) -> Change:
    name = _read(store, category_id)["name"]
    summary = f"Tope de «{name}» desde {cap.from_month}: {euros(cap.amount_cents)}."
    outcome = store.set_category_cap(
        category_id,
        from_month=cap.from_month,
        amount_cents=cap.amount_cents,
        summary=summary,
        changed_at=now,
    )
    if outcome == "no_category":
        raise NoSuchCategory(_NO_SUCH)
    if outcome == "income":
        raise CannotChangeCategory(f"«{name}» es de ingresos y no tiene tope.")
    return Change(change_id=outcome, summary=summary)


def retire_category(
    store: Store, category_id: int, retirement: Retirement, now: datetime
) -> Change:
    """From this month on: every movement and rule of it, whatever their date, moves to the
    other, and its caps for earlier months stay, so the totals those months budgeted do
    not change."""
    category = _read(store, category_id)
    target = store.category(retirement.merge_into)
    if target is None or target["id"] == category_id:
        raise NoSuchCategory("La categoría a la que se fusiona no existe.")
    if category["fixed"]:
        raise CannotChangeCategory(_fixed(category["name"], "retirar ni fusionar"))
    if target["kind"] != category["kind"]:
        raise CannotChangeCategory(
            "Solo se fusiona con otra categoría del mismo tipo: gasto con gasto "
            "e ingreso con ingreso."
        )
    if target["name"] == RENTAS:
        raise CannotChangeCategory(
            f"Nada se fusiona con «{RENTAS}»: cada ingreso suyo dice de qué origen viene."
        )
    summary = (
        f"Retirada la categoría «{category['name']}»: sus movimientos y reglas "
        f"pasan a «{target['name']}»."
    )
    outcome = store.retire_category(
        category_id,
        into_id=retirement.merge_into,
        month=now.strftime("%Y-%m"),
        summary=summary,
        changed_at=now,
    )
    if outcome in ("no_category", "no_target"):  # retired between the read and now
        raise NoSuchCategory(_NO_SUCH)
    if outcome == "other_figures":
        raise CannotChangeCategory(
            "Solo se fusiona con una categoría que cuente igual en el presupuesto: "
            "no con la del piso ni con una que no cuenta."
        )
    if isinstance(outcome, str):
        raise CannotChangeCategory("No se puede fusionar esa categoría.")
    return Change(change_id=outcome, summary=summary)


_NO_SUCH = "Esa categoría no existe."


def _read(store: Store, category_id: int) -> dict[str, Any]:
    category = store.category(category_id)
    if category is None:
        raise NoSuchCategory(_NO_SUCH)
    return category


def _name_taken(name: str) -> str:
    return f"Ya hay una categoría llamada «{name}», aunque esté retirada."


def _fixed(name: str, what: str) -> str:
    return f"«{name}» es una categoría fija: no se puede {what}."


def _change_summary(
    name: str, new_name: str | None, renamed: bool, described: bool
) -> str:
    if renamed and described:
        return (
            f"Renombrada la categoría «{name}» a «{new_name}» "
            "y cambiada su descripción."
        )
    if renamed:
        return f"Renombrada la categoría «{name}» a «{new_name}»."
    return f"Cambiada la descripción de la categoría «{name}»."
