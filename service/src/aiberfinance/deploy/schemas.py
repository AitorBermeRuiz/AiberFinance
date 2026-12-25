"""The deploy area's response model: what its endpoint gives."""

from pydantic import BaseModel


class Deploy(BaseModel):
    commit: str | None  # what its image was built from; None when run from source
