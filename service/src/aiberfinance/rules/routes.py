"""The API's rules: listing and writing them, and the rule a movement suggests."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import FastAPI, Query

from aiberfinance.ai.port import AI
from aiberfinance.changes.schemas import Change
from aiberfinance.rules.rules import (
    change_rule,
    create_rule,
    delete_rule,
    read_rules,
    suggest_rule,
)
from aiberfinance.rules.schemas import (
    NewRule,
    RuleChange,
    RulePatch,
    Rules,
    RuleSuggestion,
)
from aiberfinance.shared.bounds import Id
from aiberfinance.store import Store


def add_rule_routes(
    app: FastAPI, store: Store, now: Callable[[], datetime], *, ai: AI | None
) -> None:
    @app.get("/api/movements/{movement_id}/rule-suggestion")
    def get_rule_suggestion(
        movement_id: Id,
        category: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
    ) -> RuleSuggestion:
        """category defaults to the expense's own."""
        return suggest_rule(store, movement_id, category)

    @app.get("/api/rules")
    def get_rules() -> Rules:
        return read_rules(store)

    @app.post("/api/rules")
    def add_rule(new: NewRule) -> RuleChange:
        return create_rule(store, new, now(), ai)

    @app.patch("/api/rules/{rule_id}")
    def edit_rule(rule_id: Id, patch: RulePatch) -> RuleChange:
        return change_rule(store, rule_id, patch, now(), ai)

    @app.delete("/api/rules/{rule_id}")
    def remove_rule(rule_id: Id) -> Change:
        return delete_rule(store, rule_id, now())
