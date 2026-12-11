"""Rules: the owner's expense rules, each read as one sentence, and changing them."""

from datetime import datetime
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from aiberfinance.bounds import PositiveCents
from aiberfinance.changes import Change
from aiberfinance.movements import Movement, euros, read_movement
from aiberfinance.proposals import merchant_name
from aiberfinance.store import Store
from aiberfinance.trimming import trimmed


class Rule(BaseModel):
    id: int
    match_text: str  # the merchant contains it, in any case
    amount_cents: int | None  # only an expense of exactly this amount
    display_name: str | None  # the owner's name for the merchant
    category: str
    sentence: str  # the rule as the owner reads it, in Spanish


class Rules(BaseModel):
    rules: list[Rule]


class RuleChange(Change):
    rule: Rule
    confirmed: list[Movement]  # the pending expenses it confirmed


class RuleSuggestion(BaseModel):
    """The rule an expense suggests, to show the owner before creating it with POST
    rules."""

    match_text: str  # the merchant's name, without what varies between charges
    category: str
    sentence: str


class NewRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    match_text: str = Field(min_length=1, max_length=200)
    category: str
    amount_cents: PositiveCents | None = None
    display_name: str | None = Field(default=None, max_length=200)


class RulePatch(BaseModel):
    """What changes; what it leaves out stays. A null amount or display name clears
    it."""

    model_config = ConfigDict(extra="forbid")

    match_text: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = None
    amount_cents: PositiveCents | None = None
    display_name: str | None = Field(default=None, max_length=200)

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
        match_text, amount_cents=None, display_name=None, category=category
    )
    return RuleSuggestion(match_text=match_text, category=category, sentence=sentence)


def create_rule(store: Store, new: NewRule, now: datetime) -> RuleChange:
    return _save(store, None, new.model_dump(), "Creada", now)


def change_rule(
    store: Store, rule_id: int, patch: RulePatch, now: datetime
) -> RuleChange:
    current = _read_rule(store, rule_id).model_dump()
    return _save(
        store, rule_id, current | patch.model_dump(exclude_unset=True), "Cambiada", now
    )


def delete_rule(store: Store, rule_id: int, now: datetime) -> Change:
    """Its movements stay as they are: what it confirmed was the owner's choice."""
    summary = f"Borrada la regla «{_read_rule(store, rule_id).sentence}»."
    change_id = store.delete_rule(rule_id, summary=summary, changed_at=now)
    if change_id is None:  # deleted between the read and the delete
        raise NoSuchRule("Esa regla no existe.")
    return Change(change_id=change_id, summary=summary)


def _sentence(
    match_text: str, amount_cents: int | None, display_name: str | None, category: str
) -> str:
    """'Todo gasto de 12,40 € en Supermercado Ejemplo es Alimentación'"""
    amount = "" if amount_cents is None else f" de {euros(amount_cents)}"
    return f"Todo gasto{amount} en {display_name or match_text} es {category}"


def _save(
    store: Store, rule_id: int | None, fields: dict[str, Any], verb: str, now: datetime
) -> RuleChange:
    match_text = trimmed(fields["match_text"])
    if match_text is None:
        raise InvalidRule("Una regla necesita el texto que busca en el comercio.")
    amount, category = fields["amount_cents"], fields["category"]
    display_name = trimmed(fields["display_name"])
    summary = (
        f"{verb} la regla «{_sentence(match_text, amount, display_name, category)}»."
    )
    outcome = store.save_rule(
        rule_id,
        match_text=match_text,
        amount_cents=amount,
        display_name=display_name,
        category=category,
        summary=summary,
        changed_at=now,
    )
    if outcome == "no_rule":  # deleted between the read and the change
        raise NoSuchRule("Esa regla no existe.")
    if outcome == "no_category":
        raise InvalidRule(f"No hay ninguna categoría de gasto «{category}».")
    if outcome == "collides":
        which = "sin importe" if amount is None else "con ese importe"
        raise RuleCollides(f"Ya hay una regla para «{match_text}» {which}.")
    change_id, saved_id, confirmed = outcome
    return RuleChange(
        change_id=change_id,
        summary=summary,
        rule=_read_rule(store, saved_id),
        confirmed=[read_movement(store, m) for m in confirmed],
    )


def _read_rule(store: Store, rule_id: int) -> Rule:
    # shortcut: reads every rule to find one, a few dozen; add a store query by id
    # if the owner's rules ever reach the thousands.
    found = next((row for row in store.rules() if row["id"] == rule_id), None)
    if found is None:
        raise NoSuchRule("Esa regla no existe.")
    return _rule(found)


def _rule(row: dict[str, Any]) -> Rule:
    return Rule(
        **row,
        sentence=_sentence(
            row["match_text"], row["amount_cents"], row["display_name"], row["category"]
        ),
    )
