"""The service with a made-up AI, for the end-to-end suite: no key, same answer every run.
With an AI configured in the environment (make dev loads the repo's env file), that one.

uv run uvicorn --factory --app-dir demo serve:app
"""

from fastapi import FastAPI

from aiberfinance.ai.port import (
    ExpenseQuestion,
    RefundQuestion,
    TemplateProposal,
    TemplateQuestion,
)
from aiberfinance.ai.providers import ai_from_env
from aiberfinance.api import app_from_env


class DemoAI:
    """Puts a restaurant in Alimentación, so that beside the demo's memory (Ocio) it is
    the alternative, and a payment whose memo says «copas» and another word of a bar's
    text on the latest such bar it fits in; does not answer anything else."""

    def classify_expense(self, question: ExpenseQuestion) -> str | None:
        words = (question.merchant or "").split()
        return "Alimentación" if "RESTAURANTE" in words else None

    def propose_refund(self, question: RefundQuestion) -> list[tuple[int, int]] | None:
        words = set((question.memo or "").upper().split())
        if "COPAS" not in words:
            return None
        bar = next(
            (
                e
                for e in question.expenses
                if "BAR" in (merchant := set((e.merchant or "").split()))
                and merchant & (words - {"COPAS"})
                and e.remaining_cents >= question.amount_cents
            ),
            None,
        )
        return [(bar.id, question.amount_cents)] if bar else None

    def propose_statement_template(
        self, question: TemplateQuestion
    ) -> TemplateProposal | None:
        """Reads the invented banks of the end-to-end suite: a semicolon CSV whose first
        cell is the bank's name and whose header cells start with Fecha, Concepto, Importe
        and Saldo."""
        wanted = {
            "booking_date": "Fecha",
            "text": "Concepto",
            "amount": "Importe",
            "balance": "Saldo",
        }
        for row in question.rows:
            columns = {
                datum: cell
                for datum, start in wanted.items()
                for cell in row
                if cell.startswith(start)
            }
            if len(columns) == len(wanted):
                return TemplateProposal(
                    bank_name=question.rows[0][0],
                    columns=columns,
                    date_format="%d/%m/%Y",
                    decimal_mark=",",
                    newest_first=True,
                )
        return None


def app() -> FastAPI:
    return app_from_env(ai=ai_from_env() or DemoAI())
