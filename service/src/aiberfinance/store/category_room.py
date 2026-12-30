"""What an expense category has left to pay back in a month: no refund, of the category or
of one of its expenses, takes it below zero."""

import json
import sqlite3

from aiberfinance.store.base import StoreBase


def net_spent(category: str, month: str, counting: str = "1") -> str:
    """What the expenses of a category dated in a month cost once their refunds and the
    category's own of that month are taken off. A fragment of SQL, as its arguments:
    the category's id, the month, and which refunds count, by their payment `paid`."""
    return f"""(
        SELECT ifnull(sum(CASE spent.kind WHEN 'refund' THEN -spent.amount_cents
                 ELSE spent.amount_cents - (
                   SELECT ifnull(sum(back.amount_cents), 0) FROM split back
                     JOIN movement paid ON paid.id = back.movement_id
                    WHERE back.refund_of_id = spent.movement_id AND {counting}) END), 0)
          FROM movement paid JOIN split spent ON spent.movement_id = paid.id
         WHERE spent.category_id = {category}
           AND paid.date BETWEEN {month} || '-01' AND {month} || '-31'
           AND (spent.kind = 'expense' OR {counting}))"""


def left_to_pay_back(refunded: str, counting: str = "1") -> str:
    """What expense m, whose split is s, has left: its cost without what it is refunded,
    and no more than its category has left that month. A fragment of SQL."""
    own = f"-m.amount_cents - {refunded}"
    return f"min({own}, ifnull({category_left_if_refunded(counting)}, {own}))"


def category_left_if_refunded(counting: str = "1") -> str:
    """What the category of expense m, whose split is s, has left in its month, only
    worked out when the category has refunds of its own there, else NULL: without them
    it always has at least what its expenses have. A fragment of SQL."""
    month = "substr(m.date, 1, 7)"
    return f"""(CASE WHEN EXISTS (
            SELECT 1 FROM split of_category
              JOIN movement paid ON paid.id = of_category.movement_id
             WHERE of_category.kind = 'refund'
               AND of_category.category_id = s.category_id
               AND substr(paid.date, 1, 7) = {month} AND {counting})
        THEN {net_spent("s.category_id", month, counting)} END)"""


def months_below_zero(connection: sqlite3.Connection) -> list[tuple[int, str]]:
    """The (category id, month) with refunds of the category that pay back more than it
    spent. None once a change ends."""
    return [
        (category, month)
        for category, month in connection.execute(
            f"""
            SELECT DISTINCT r.category_id, substr(p.date, 1, 7) AS month
              FROM split r JOIN movement p ON p.id = r.movement_id
             WHERE r.kind = 'refund' AND r.category_id IS NOT NULL
               AND {net_spent("r.category_id", "substr(p.date, 1, 7)")} < 0
             ORDER BY month, r.category_id
            """
        )
    ]


class CategoryRoomStore(StoreBase):
    def category_left(self, category: str, month: str) -> int:
        """What the category has left to pay back in the month ('YYYY-MM'), with every
        refund counted, pending ones too."""
        with self._connect() as connection:
            [left] = connection.execute(
                "SELECT "
                + net_spent("(SELECT id FROM category WHERE name = :name)", ":month"),
                {"name": category, "month": month},
            ).fetchone()
            return int(left)

    def fit_in_their_categories(self, parts: list[tuple[int | None, int]]) -> bool:
        """Whether refunds of these expenses, each (expense id, cents), leave no category
        below zero together. (None, cents) is income: it pays nothing back."""
        with self._connect() as connection:
            return not connection.execute(
                f"""
                SELECT 1 FROM json_each(?) part
                  JOIN movement m ON m.id = part.value ->> 0
                  JOIN split s ON s.movement_id = m.id AND s.kind = 'expense'
                 GROUP BY s.category_id, substr(m.date, 1, 7)
                HAVING sum(part.value ->> 1)
                       > {net_spent("s.category_id", "substr(m.date, 1, 7)")}
                """,
                (json.dumps(parts),),
            ).fetchone()
