"""A category never ends a month below zero: when a later change to an expense would
leave it there, its refunds without an expense go back to pending, and undo puts them
back."""

import sqlite3
from pathlib import Path
from typing import Any

import httpx2
from conftest import (
    CARD_PURCHASE,
    Capture,
    card_purchase_line,
    openbank_account_file,
    upload,
)
from fastapi.testclient import TestClient
from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import initialize, invariant, rule
from test_refunding_a_category_without_naming_the_expense import (
    FOOD,
    bizum,
    choose,
    expense,
    movement,
    payment,
    refund_food,
    spent,
)
from test_undoing_any_sequence_of_changes import Changes, nth, then_undo

SPLITS = "/api/movements/{movement_id}/splits"


def sent_back_and_undone(
    api: TestClient, refund: int, answer: httpx2.Response, left: int = 0
) -> None:
    """The change sent the refund back to pending, out of the category, and undoing it
    puts it back as it was."""
    assert answer.status_code == 200, answer.text
    waiting = movement(api, refund)
    assert waiting["status"] == "pending"
    assert waiting["splits"][0]["category"] != FOOD
    assert spent(api) == left
    undo = api.post(f"/api/changes/{answer.json()['change_id']}/undo")
    assert undo.status_code == 200, undo.text
    back = movement(api, refund)
    assert back["status"] == "confirmed"
    assert [(s["kind"], s["category"]) for s in back["splits"]] == [("refund", FOOD)]


def test_deleting_an_expense_sends_the_refunds_back(api: TestClient) -> None:
    groceries = expense(api, 5000)
    expense(api, 1000)
    refund = refund_food(api, 4000)

    answer = api.delete(f"/api/movements/{groceries}")

    sent_back_and_undone(api, refund, answer, left=1000)


def test_a_refund_that_still_fits_stays(api: TestClient) -> None:
    groceries = expense(api, 5000)
    expense(api, 4000)
    refund = refund_food(api, 4000)

    api.delete(f"/api/movements/{groceries}")

    assert movement(api, refund)["status"] == "confirmed"
    assert spent(api) == 0


def test_only_the_latest_refunds_that_no_longer_fit_go_back(api: TestClient) -> None:
    groceries = expense(api, 5000)
    expense(api, 5000)
    first = refund_food(api, 4000)
    latest = refund_food(api, 4000)

    answer = api.delete(f"/api/movements/{groceries}")

    assert movement(api, first)["status"] == "confirmed"
    sent_back_and_undone(api, latest, answer, left=1000)


def test_expenses_of_one_category_share_what_it_has_left_when_a_payment_is_split(
    api: TestClient,
) -> None:
    food = [expense(api, 5000), expense(api, 5000)]
    home = expense(api, 500, "Hogar")
    refund_food(api, 9000)  # leaves 10 euros for the two
    paid = payment(api, 2000)

    def parts_among(**query: Any) -> list[dict[str, Any]]:
        answer = api.get(f"/api/movements/{paid}/refund-candidates", params=query)
        assert answer.status_code == 200, answer.text
        return list(answer.json()["parts"])

    def back(parts: list[dict[str, Any]], expenses: list[int]) -> int:
        return sum(p["amount_cents"] for p in parts if p["refund_of"] in expenses)

    shared = parts_among(ticked=[*food, home])
    typed = parts_among(typed=[f"{food[0]}:800", f"{food[1]}:800"])

    assert (back(shared, food), back(shared, [home])) == (1000, 500)
    assert back(typed, food) == 1000
    for parts in (shared, typed):
        assert sum(p["amount_cents"] for p in parts) == 2000
        assert choose(api, paid, parts=parts).status_code == 200


def test_changing_the_category_of_an_expense_sends_the_refunds_back(
    api: TestClient,
) -> None:
    groceries = expense(api, 5000)
    refund = refund_food(api, 4000)

    answer = choose(api, groceries, category="Hogar")

    sent_back_and_undone(api, refund, answer)


def test_turning_an_expense_into_a_transfer_sends_the_refunds_back(
    api: TestClient,
) -> None:
    groceries = expense(api, 5000)
    refund = refund_food(api, 4000)

    answer = api.put(
        f"/api/movements/{groceries}/transfer", json={"account": "Openbank"}
    )

    sent_back_and_undone(api, refund, answer)


def test_a_rule_that_changes_a_pending_expense_sends_the_refunds_back(
    api: TestClient, capture: Capture
) -> None:
    bought = capture(CARD_PURCHASE).json()["movement_id"]
    category = movement(api, bought)["splits"][0]["category"]
    paid = payment(api, 1000)
    assert choose(api, paid, refund_category=category).status_code == 200

    answer = api.post(
        "/api/rules", json={"match_text": "SUPERMERCADO", "category": FOOD}
    )

    assert answer.status_code == 200, answer.text
    assert movement(api, paid)["status"] == "pending"
    assert spent(api, category=category) == 0
    assert api.post(f"/api/changes/{answer.json()['change_id']}/undo").is_success
    assert movement(api, paid)["splits"][0]["category"] == category
    assert movement(api, paid)["status"] == "confirmed"


def test_a_line_that_lowers_an_expense_sends_the_refunds_back(
    api: TestClient, capture: Capture
) -> None:
    bought = capture(CARD_PURCHASE).json()["movement_id"]
    assert choose(api, bought, category=FOOD).status_code == 200
    refund = refund_food(api, 1240)
    line = card_purchase_line("03/11/2026", "SUPERMERCADO EJEMPLO", "-10,00", "990,00")

    answer = upload(api, ("extracto.xls", openbank_account_file(line)))

    (imported,) = answer.json()["files"]
    assert imported["lines_joined"] == 1
    assert movement(api, refund)["status"] == "pending"
    assert spent(api) == 1000
    assert api.post(f"/api/changes/{imported['change_id']}/undo").is_success
    assert movement(api, refund)["status"] == "confirmed"
    assert spent(api) == 0


def test_undoing_what_a_later_refund_needs_is_refused(api: TestClient) -> None:
    bought = expense(api, 5000, "Hogar")
    corrected = choose(api, bought, category=FOOD).json()["change_id"]
    refund = refund_food(api, 4000)

    undo = api.post(f"/api/changes/{corrected}/undo")

    assert undo.status_code == 409
    assert undo.json()["detail"] == (
        "No se puede deshacer: una categoría quedaría por debajo de cero, por los "
        "reembolsos que ya tiene ese mes."
    )
    assert movement(api, refund)["status"] == "confirmed"
    assert spent(api) == 1000


def test_undoing_moves_a_proposed_refund_out_of_the_way(
    api: TestClient, capture: Capture
) -> None:
    expense(api, 2000)
    corrected = choose(api, expense(api, 2000, "Hogar"), category=FOOD)
    confirmed = bizum(capture, "20,00")
    assert choose(api, confirmed, refund_category=FOOD).status_code == 200
    proposed = bizum(capture, "20,00")
    assert movement(api, proposed)["splits"][0]["category"] == FOOD

    undo = api.post(f"/api/changes/{corrected.json()['change_id']}/undo")

    assert undo.status_code == 200, undo.text
    assert movement(api, confirmed)["status"] == "confirmed"
    assert movement(api, proposed)["splits"][0]["category"] != FOOD
    assert spent(api) == 0


def test_retiring_a_category_takes_its_refunds_to_the_other(api: TestClient) -> None:
    expense(api, 5000)
    refund = refund_food(api, 4000)
    ids = {c["name"]: c["id"] for c in api.get("/api/categories").json()["categories"]}

    answer = api.post(
        f"/api/categories/{ids[FOOD]}/retire", json={"merge_into": ids["Hogar"]}
    )

    assert answer.status_code == 200, answer.text
    assert movement(api, refund)["splits"][0]["category"] == "Hogar"
    assert spent(api, category="Hogar") == 1000


def spent_net(store_path: Path) -> list[tuple[str, str, int]]:
    """What each expense category cost in each month, worked out here row by row and not
    with the service's own sums."""
    with sqlite3.connect(store_path) as store:
        splits = store.execute(
            "SELECT s.movement_id, s.kind, c.name, s.refund_of_id, s.amount_cents, "
            "substr(m.date, 1, 7) FROM split s JOIN movement m ON m.id = s.movement_id "
            "LEFT JOIN category c ON c.id = s.category_id"
        ).fetchall()
    of = {
        m: (name, month) for m, kind, name, _, _, month in splits if kind == "expense"
    }
    net: dict[tuple[str, str], int] = {}
    for _, kind, name, refund_of, cents, month in splits:
        if kind == "income":
            continue
        key = of[refund_of] if refund_of is not None else (name, month)
        net[key] = net.get(key, 0) + (cents if kind == "expense" else -cents)
    return [(name, month, cents) for (name, month), cents in net.items()]


class ChangesWithCategoryRefunds(Changes):
    """Any sequence of changes, with refunds of a category among them. It starts with some,
    so most changes to an expense could leave a category below zero."""

    @initialize()
    def refund_two_categories(self) -> None:
        for category, cost, back in ((FOOD, 1240, 1000), ("Otros", 2000, 2000)):
            self.movements.append(expense(self.api, cost, category))
            self.movements.append(payment(self.api, back))
            answer = choose(self.api, self.movements[-1], refund_category=category)
            assert answer.status_code == 200, answer.text
            self.changes.append(answer.json()["change_id"])

    @rule(
        movement=nth,
        category=st.sampled_from([FOOD, "Otros", "Otros ingresos"]),
        expense=st.none() | nth,
        then_undo=then_undo,
    )
    def refund_a_category(
        self, movement: int, category: str, expense: int | None, then_undo: bool
    ) -> None:
        paid = self.movement(movement)
        body: dict[str, Any] = {"refund_category": category}
        cents = self.request("GET", f"/api/movements/{paid}").json().get("amount_cents")
        if expense is not None and cents is not None and cents > 1:
            body = {
                "parts": [
                    {"amount_cents": 1, "refund_of": self.movement(expense)},
                    {"amount_cents": cents - 1, "refund_category": category},
                ]
            }
        self.send("PUT", SPLITS, {"movement_id": paid}, body, then_undo)

    @invariant()
    def no_category_is_below_zero(self) -> None:
        below = [row for row in spent_net(self.store_path) if row[2] < 0]
        assert not below, f"below zero: {below}"


TestAnySequenceWithCategoryRefunds = ChangesWithCategoryRefunds.TestCase
TestAnySequenceWithCategoryRefunds.settings = settings(stateful_step_count=30)
