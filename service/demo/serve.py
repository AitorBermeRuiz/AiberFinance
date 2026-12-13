"""The service with a made-up AI, for the end-to-end suite: no key, same answer every run.
With an AI configured in the environment (make dev loads the repo's env file), that one.

uv run uvicorn --factory --app-dir demo serve:app
"""

from fastapi import FastAPI

from aiberfinance.ai import ExpenseQuestion
from aiberfinance.ai_providers import ai_from_env
from aiberfinance.api import app_from_env


class DemoAI:
    """Puts a restaurant in Alimentación, so that beside the demo's memory (Ocio) it is
    the alternative; does not answer anything else."""

    def classify_expense(self, question: ExpenseQuestion) -> str | None:
        words = (question.merchant or "").split()
        return "Alimentación" if "RESTAURANTE" in words else None


def app() -> FastAPI:
    return app_from_env(ai=ai_from_env() or DemoAI())
