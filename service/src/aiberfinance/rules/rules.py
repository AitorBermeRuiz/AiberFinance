"""Rules: the owner's expense, income and refund rules, each read as one sentence, and
changing them."""

from datetime import datetime
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from aiberfinance.ai.port import AI
from aiberfinance.assets.assets import asset_problem
from aiberfinance.budget.categories import CategoryRetired
from aiberfinance.changes.schemas import Change
from aiberfinance.movements.movements import euros, on_claim, read_movement
from aiberfinance.movements.schemas import Movement
from aiberfinance.rules.incoming_payments import rule_proposal
from aiberfinance.rules.proposals import merchant_name
from aiberfinance.shared.bounds import PositiveCents
from aiberfinance.shared.trimming import trimmed
from aiberfinance.store import Store
from aiberfinance.store.rules import Recurrence

RuleKind = Literal["expense", "income", "refund"]


class Rule(BaseModel):
    id: int
    kind: RuleKind
    # An expense's merchant contains it; an income or refund comes from this contact.
    # Either in any case.
    match_text: str
    amount_cents: int | None  # only a movement of exactly this amount
    display_name: str | None  # the owner's name for the merchant or the contact
    category: str | None  # None for a refund: it counts in its expense's
    asset: str | None  # income: the asset its rent comes from
    refund_merchant: str | None  # refund: pays back the latest expense at this merchant
    frequency: Literal["monthly", "yearly"] | None  # set: it is a recurring payment too
    sentence: str  # the rule as the owner reads it, in Spanish


class Rules(BaseModel):
    rules: list[Rule]


class RuleChange(Change):
    rule: Rule
    confirmed: list[Movement]  # the pending movements it confirmed


class RuleSuggestion(BaseModel):
    """The rule an expense suggests, to show the owner before creating it with POST
    rules."""

    match_text: str  # the merchant's name, without what varies between charges
    category: str
    sentence: str


class NewRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: RuleKind = "expense"
    match_text: str = Field(min_length=1, max_length=200)
    category: str | None = None
    amount_cents: PositiveCents | None = None
    display_name: str | None = Field(default=None, max_length=200)
    asset: str | None = None
    refund_merchant: str | None = Field(default=None, max_length=200)


class RulePatch(BaseModel):
    """What changes; what it leaves out stays. A null amount or display name clears
    it."""

    model_config = ConfigDict(extra="forbid")

    match_text: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = None
    amount_cents: PositiveCents | None = None
    display_name: str | None = Field(default=None, max_length=200)
    asset: str | None = None
    refund_merchant: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def keeps_text_and_category(self) -> Self:
        if any(
            getattr(self, field) is None
            for field in self.model_fields_set & {"match_text", "category"}
        ):
            raise ValueError("a rule always has a text and a category")
        return self


class NoSuchRule(Exception):
    pass


class InvalidRule(Exception):
    pass


class RuleCollides(Exception):
    pass


class NoRuleFor(Exception):
    """The movement cannot suggest a rule."""


def read_rules(store: Store) -> Rules:
    return Rules(rules=[_rule(row) for row in store.rules()])


def suggest_rule(
    store: Store, movement_id: int, category: str | None
) -> RuleSuggestion:
    """category defaults to the expense's own."""
    movement = read_movement(store, movement_id)
    expense = movement.splits[0] if movement.splits else None  # a transfer has none
    if (
        movement.merchant is None
        or expense is None
        or expense.kind != "expense"
        or expense.category is None
    ):
        raise NoRuleFor("Solo un gasto con el texto del banco admite una regla.")
    category = category or expense.category
    if not any(
        c["name"] == category and c["kind"] == "expense" for c in store.categories()
    ):
        raise InvalidRule(f"No hay ninguna categoría de gasto «{category}».")
    match_text = merchant_name(movement.merchant)
    sentence = _sentence(
        {
            "kind": "expense",
            "match_text": match_text,
            "amount_cents": None,
            "display_name": None,
            "category": category,
        }
    )
    return RuleSuggestion(match_text=match_text, category=category, sentence=sentence)


def create_rule(store: Store, new: NewRule, now: datetime, ai: AI | None) -> RuleChange:
    return save_rule(store, None, new.model_dump(), "Creada", now, ai)


def change_rule(
    store: Store, rule_id: int, patch: RulePatch, now: datetime, ai: AI | None
) -> RuleChange:
    current = read_rule(store, rule_id).model_dump()
    return save_rule(
        store,
        rule_id,
        current | patch.model_dump(exclude_unset=True),
        "Cambiada",
        now,
        ai,
    )


def delete_rule(store: Store, rule_id: int, now: datetime) -> Change:
    """Its movements stay as they are: what it confirmed was the owner's choice."""
    summary = f"Borrada la regla «{read_rule(store, rule_id).sentence}»."
    change_id = store.delete_rule(rule_id, summary=summary, changed_at=now)
    if change_id is None:  # deleted between the read and the delete
        raise NoSuchRule("Esa regla no existe.")
    return Change(change_id=change_id, summary=summary)


def _sentence(rule: dict[str, Any]) -> str:
    """'Todo gasto de 12,40 € en Supermercado Ejemplo es Alimentación', 'Todo pago de
    Ana López G. es Rentas de Piso Ejemplo'"""
    amount_cents = rule["amount_cents"]
    amount = "" if amount_cents is None else f" de {euros(amount_cents)}"
    who = rule["display_name"] or rule["match_text"]
    if rule["kind"] == "expense":
        return f"Todo gasto{amount} en {who} es {rule['category']}"
    if rule["kind"] == "refund":
        return (
            f"Todo pago{amount} de {who} es el reembolso de tu último gasto en "
            f"{rule['refund_merchant']}"
        )
    asset = f" de {rule['asset']}" if rule["asset"] else ""
    return f"Todo pago{amount} de {who} es {rule['category']}{asset}"


def save_rule(
    store: Store,
    rule_id: int | None,
    fields: dict[str, Any],
    verb: str,
    now: datetime,
    ai: AI | None,
    recurrence: Recurrence | None = None,
) -> RuleChange:
    """Create the rule (rule_id None) or change it with these fields; with a recurrence it
    is a recurring payment too, and the summary says so."""
    fields = _checked(fields)
    match_text, amount = fields["match_text"], fields["amount_cents"]
    category, asset = fields["category"], fields["asset"]
    summary = (
        f"{verb} la regla «{_sentence(fields)}»."
        if recurrence is None
        else f"{verb} el pago recurrente «{_sentence(fields)}», {_every(recurrence)}."
    )
    outcome = store.save_rule(
        rule_id,
        kind=fields["kind"],
        match_text=match_text,
        amount_cents=amount,
        display_name=fields["display_name"],
        category=category,
        asset=asset,
        refund_merchant=fields["refund_merchant"],
        propose=rule_proposal,
        claims=on_claim(ai),
        summary=summary,
        changed_at=now,
        recurrence=recurrence,
    )
    if outcome == "no_rule":  # deleted between the read and the change
        raise NoSuchRule("Esa regla no existe.")
    if outcome == "retired_category":
        raise CategoryRetired(category or "")
    if outcome == "no_category":
        kind = "gasto" if fields["kind"] == "expense" else "ingreso"
        raise InvalidRule(f"No hay ninguna categoría de {kind} «{category}».")
    if outcome == "no_asset":
        raise InvalidRule(f"No hay ningún origen «{asset}».")
    if outcome == "no_account":
        raise InvalidRule(
            f"No hay ninguna cuenta «{recurrence and recurrence.account}»."
        )
    if outcome == "collides":
        which = "sin importe" if amount is None else "con ese importe"
        raise RuleCollides(f"Ya hay una regla para «{match_text}» {which}.")
    change_id, saved_id, confirmed = outcome
    return RuleChange(
        change_id=change_id,
        summary=summary,
        rule=read_rule(store, saved_id),
        confirmed=[read_movement(store, m) for m in confirmed],
    )


def _every(recurrence: Recurrence) -> str:
    return "cada mes" if recurrence.frequency == "monthly" else "cada año"


def _checked(fields: dict[str, Any]) -> dict[str, Any]:
    """The fields trimmed, refused when the rule's kind lacks one it needs or has one
    it does not take."""
    kind = fields["kind"]
    fields = fields | {
        key: trimmed(fields[key])
        for key in ("match_text", "display_name", "refund_merchant")
    }
    if fields["match_text"] is None:
        raise InvalidRule(
            "Una regla necesita el texto que busca en el comercio."
            if kind == "expense"
            else "Una regla de ingreso o de reembolso necesita el contacto que paga."
        )
    if kind != "refund" and fields["refund_merchant"] is not None:
        raise InvalidRule(
            "Solo una regla de reembolso lleva el comercio del gasto que devuelve."
        )
    if kind == "expense" and fields["asset"] is not None:
        raise InvalidRule("Solo una regla de ingreso lleva origen.")
    if kind != "refund" and fields["category"] is None:
        raise InvalidRule("Una regla de gasto o de ingreso necesita su categoría.")
    if kind == "income" and (
        wrong := asset_problem(fields["category"], fields["asset"])
    ):
        raise InvalidRule(wrong)
    if kind == "refund" and (fields["category"] or fields["asset"]) is not None:
        raise InvalidRule(
            "Una regla de reembolso no lleva categoría ni origen: cuenta en su gasto."
        )
    if kind == "refund" and fields["amount_cents"] is None:
        raise InvalidRule("Una regla de reembolso necesita el importe exacto.")
    if kind == "refund" and fields["refund_merchant"] is None:
        raise InvalidRule(
            "Una regla de reembolso necesita el comercio del gasto que devuelve."
        )
    return fields


def read_rule(store: Store, rule_id: int) -> Rule:
    # shortcut: reads every rule to find one, a few dozen; add a store query by id
    # if the owner's rules ever reach the thousands.
    found = next((row for row in store.rules() if row["id"] == rule_id), None)
    if found is None:
        raise NoSuchRule("Esa regla no existe.")
    return _rule(found)


def _rule(row: dict[str, Any]) -> Rule:
    return Rule(**row, sentence=_sentence(row))
