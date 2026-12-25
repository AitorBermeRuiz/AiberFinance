"""The API's deploy: which commit is running, so a deploy can prove that it landed."""

from fastapi import FastAPI

from aiberfinance.deploy.schemas import Deploy


def add_deploy_routes(app: FastAPI, commit: str | None) -> None:
    @app.get("/api/deploy")
    def get_deploy() -> Deploy:
        """The commit this service was built from."""
        return Deploy(commit=commit)
